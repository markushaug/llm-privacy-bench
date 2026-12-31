"""Shared driver for Local LLM Proxy (`llmp`) in `standard` and `strict` modes.

Runs the real zero-dependency Node.js `createProxyServer` on `127.0.0.1` against
an isolated temporary `dataDir` and an in-memory keychain (the developer's live
`~/.local-llm-proxy` directory and macOS Keychain are never read or written).

- `detect(text, lang)` calls `scanSensitiveSpans` in-process and converts JS
  UTF-16 code-unit indices to Python Unicode code-point offsets.
- `payload(messages, lang)` sends a real `POST /v1/chat/completions` with a
  minted `llmp_...` virtual key through the HTTP proxy to `Capture` (the fake
  OpenAI upstream). Policy blocks (`HTTP 400 privacy_shield_blocked` on leaked
  secrets) return `{"blocked": category}` per the `pbench.systems` contract.
"""

from __future__ import annotations

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from pbench.systems._capture import Capture, free_port, post_chat, wait_http

DEFAULT_LLMP_ROOT = Path(__file__).resolve().parents[3] / "local-llm-proxy"

BRIDGE_MJS = r"""
import http from "node:http";
import path from "node:path";
import { pathToFileURL } from "node:url";

const [llmpRoot, dataDir, mode, nerEngine, proxyPortStr, detectPortStr, upstreamUrl] = process.argv.slice(2);
const proxyPort = Number(proxyPortStr);
const detectPort = Number(detectPortStr);

const imp = (rel) => import(pathToFileURL(path.join(llmpRoot, rel)).href);
const { createStore } = await imp("src/store.mjs");
const { createProxyServer } = await imp("src/server.mjs");
const { resolveEffectivePrivacy, scanSensitiveSpans } = await imp("src/privacy.mjs");

function createMemoryKeychain() {
  const map = new Map();
  return {
    service: "pbench-memory",
    hasSecret: (id) => map.has(id),
    getSecret: (id) => map.get(id) ?? null,
    setSecret: (id, val) => { map.set(id, String(val)); },
    deleteSecret: (id) => map.delete(id),
  };
}

function utf16SpansToCodePoints(text, spans) {
  if (!spans.length) return [];
  // Fast path: BMP-only string (UTF-16 length === code-point length)
  const cps = Array.from(text);
  if (cps.length === text.length) {
    return spans.map((s) => [s.start, s.end, s.category]);
  }
  // Build UTF-16 offset -> code-point index map
  const u16ToCp = new Int32Array(text.length + 1);
  let u16 = 0;
  for (let cpIdx = 0; cpIdx < cps.length; cpIdx += 1) {
    u16ToCp[u16] = cpIdx;
    const step = cps[cpIdx].length; // 1 or 2 UTF-16 code units
    if (step === 2) u16ToCp[u16 + 1] = cpIdx;
    u16 += step;
  }
  u16ToCp[text.length] = cps.length;
  return spans.map((s) => [u16ToCp[s.start], u16ToCp[s.end], s.category]);
}

const store = createStore({ dataDir });
store.updatePrivacy({ preset: mode, nerEngine, maskQuasiIdentifiers: true });
const keychain = createMemoryKeychain();
keychain.setSecret("openai", "sk-pbench-upstream");
store.updateProviderMeta("openai", { baseUrl: upstreamUrl, keyHint: "sk-p…ream" });
const { token } = store.mintVirtualKey({ name: "pbench", allowedProviders: ["openai"] });

const proxy = createProxyServer({ store, keychain, port: proxyPort });
await new Promise((resolve) => proxy.listen(proxyPort, "127.0.0.1", resolve));

const effectivePolicy = resolveEffectivePrivacy(store.getPrivacy(), {
  provider: "openai",
  isLocalProvider: false,
  model: "gpt-4o-mini",
});

const detectServer = http.createServer(async (req, res) => {
  if (req.method === "GET" && req.url === "/health") {
    res.writeHead(200, { "content-type": "application/json" });
    return res.end(JSON.stringify({ ok: true, token }));
  }
  if (req.method === "POST" && req.url === "/detect") {
    const chunks = [];
    for await (const c of req) chunks.push(c);
    const { text } = JSON.parse(Buffer.concat(chunks).toString("utf8"));
    const spans = await scanSensitiveSpans(String(text || ""), effectivePolicy);
    const out = utf16SpansToCodePoints(String(text || ""), spans);
    const body = Buffer.from(JSON.stringify({ spans: out }));
    res.writeHead(200, { "content-type": "application/json", "content-length": body.length });
    return res.end(body);
  }
  res.writeHead(404);
  res.end();
});
await new Promise((resolve) => detectServer.listen(detectPort, "127.0.0.1", resolve));
"""


class LlmpSystem:
    supports_payload = True
    mode = "standard"
    ner_engine = "auto"

    def setup(self) -> None:
        self.llmp_root = Path(os.environ.get("LLMP_PATH", str(DEFAULT_LLMP_ROOT))).resolve()
        pkg_path = self.llmp_root / "package.json"
        if not pkg_path.exists():
            raise RuntimeError(f"local-llm-proxy not found at {self.llmp_root} (set LLMP_PATH)")
        self.pkg_version = json.loads(pkg_path.read_text()).get("version", "unknown")

        node = shutil.which("node")
        if not node:
            raise RuntimeError("node (>=22) not found in PATH")

        self.tmpdir = tempfile.TemporaryDirectory(prefix=f"pbench-llmp-{self.mode}-")
        bridge_file = Path(self.tmpdir.name) / "bridge.mjs"
        bridge_file.write_text(BRIDGE_MJS, encoding="utf-8")

        self.capture = Capture()
        self.proxy_port = free_port()
        self.detect_port = free_port()

        data_dir = Path(self.tmpdir.name) / "data"
        data_dir.mkdir(parents=True, exist_ok=True)

        bench_model_dir = Path.home() / ".cache" / "privaite-bench" / "llmp-pii-ane-256"
        env = {**os.environ, "LLMP_NEURAL_MODEL_DIR": str(bench_model_dir)}

        self.proc = subprocess.Popen(
            [
                node,
                str(bridge_file),
                str(self.llmp_root),
                str(data_dir),
                self.mode,
                self.ner_engine,
                str(self.proxy_port),
                str(self.detect_port),
                f"http://127.0.0.1:{self.capture.port}",
            ],
            cwd=str(self.llmp_root),
            env=env,
            stdout=sys.stderr,
            stderr=sys.stderr,
        )
        atexit.register(self._cleanup)
        wait_http(f"http://127.0.0.1:{self.detect_port}/health", timeout=30)
        with urllib.request.urlopen(f"http://127.0.0.1:{self.detect_port}/health", timeout=5) as r:
            self.virtual_token = json.loads(r.read())["token"]

    def _cleanup(self) -> None:
        if getattr(self, "proc", None) and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if getattr(self, "tmpdir", None):
            try:
                self.tmpdir.cleanup()
            except OSError:
                pass

    def detect(self, text: str, lang: str):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.detect_port}/detect",
            data=json.dumps({"text": text, "lang": lang}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as r:
            spans = json.loads(r.read())["spans"]
        return [(int(s), int(e), str(lbl)) for s, e, lbl in spans]

    def payload(self, messages: list, lang: str):
        self.capture.last = None
        status, body = post_chat(
            f"http://127.0.0.1:{self.proxy_port}/v1/chat/completions",
            {"model": "gpt-4o-mini", "messages": messages},
            {"Authorization": f"Bearer {self.virtual_token}"},
        )
        if status == 400:
            try:
                err = json.loads(body).get("error") or {}
                if err.get("type") == "privacy_shield_blocked":
                    return {"blocked": err.get("category") or "secret"}
            except ValueError:
                pass
        if self.capture.last is None:
            return {"failed_closed": f"status {status}: {body[:160]}"}
        return self.capture.last["messages"]

    def info(self) -> dict:
        return {
            "version": self.pkg_version,
            "mode": self.mode,
            "ner_engine": self.ner_engine if self.mode != "standard" else "off",
        }
