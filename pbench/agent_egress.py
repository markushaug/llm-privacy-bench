"""Agent Wire & Telemetry Egress Suite (`python -m pbench.agent_egress`).

Measures **10 real coding-agent egress surfaces** on the localhost TCP wire
across live local MacBook HTTP proxies (zero external API keys required):

  1. `direct`             — client -> wire recorder (unprotected baseline)
  2. `llmp_standard`      — client -> Local LLM Proxy (Standard) -> wire recorder
  3. `llmp_strict`        — client -> Local LLM Proxy (Strict · Swift ANE) -> wire recorder
  4. `privaite_ultrafast` — client -> PrivAiTe 0.8.5 (ultrafast ANE HTTP server) -> wire recorder
  5. `llm_shield_proxy`   — client -> LLM-Shield-Proxy (balanced HTTP server) -> wire recorder

Writes reproducible JSON + Markdown report to `results/agent_egress.json` and
`AGENT_EGRESS.md`.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import statistics
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pbench.systems._capture import COMPLETION, free_port, wait_http
from pbench.systems._llmp import BRIDGE_MJS, DEFAULT_LLMP_ROOT

REPO = Path(__file__).resolve().parents[1]


class WireCapture:
    """Records both raw HTTP headers AND parsed JSON body arriving on the upstream socket."""

    def __init__(self) -> None:
        self.last_headers: dict[str, str] = {}
        self.last_raw_body: str = ""
        self.last_json: dict | None = None
        cap = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def do_GET(self) -> None:
                out = json.dumps({"data": [{"id": "gpt-4o-mini", "object": "model"}]}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8", errors="replace")
                cap.last_headers = {k.lower(): v for k, v in self.headers.items()}
                cap.last_raw_body = raw
                try:
                    cap.last_json = json.loads(raw)
                except ValueError:
                    cap.last_json = None
                out = json.dumps(COMPLETION).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

        self.port = free_port()
        self.server = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


def _png_chunk(ctype: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + ctype + payload + b"\x00\x00\x00\x00"


def make_exif_png_b64(marker: str) -> str:
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = _png_chunk(b"IHDR", b"\x01" * 13)
    exif = _png_chunk(b"eXIf", f"Exif\x00\x00{marker}".encode("ascii"))
    text = _png_chunk(b"tEXt", f"Author\x00{marker}".encode("ascii"))
    idat = _png_chunk(b"IDAT", b"\x78\x9c\x63\x00\x00\x00\x02\x00\x01")
    iend = _png_chunk(b"IEND", b"")
    return base64.b64encode(sig + ihdr + exif + text + idat + iend).decode("ascii")


def make_exif_jpeg_b64(marker: str) -> str:
    def seg(m: int, p: bytes) -> bytes:
        return bytes([0xFF, m]) + struct.pack(">H", len(p) + 2) + p

    raw = (
        b"\xff\xd8"
        + seg(0xE0, b"JFIF\x00\x01\x01")
        + seg(0xE1, f"Exif\x00\x00{marker}".encode("ascii"))
        + seg(0xFE, f"Host:{marker}".encode("ascii"))
        + b"\xff\xda\x00\x04\x01\x02\xaa\xbb\xff\xd9"
    )
    return base64.b64encode(raw).decode("ascii")


def _post(url: str, body: dict, headers: dict[str, str]) -> tuple[int, str, float]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, method="POST", headers={"Content-Type": "application/json", **headers}
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            txt = r.read().decode("utf-8", errors="replace")
            return r.status, txt, (time.perf_counter() - t0) * 1000.0
    except urllib.error.HTTPError as exc:
        txt = exc.read().decode("utf-8", errors="replace")
        return exc.code, txt, (time.perf_counter() - t0) * 1000.0


def _b64_contains(raw_body: str, marker: str) -> bool:
    """Check whether `marker` survives inside any Base64 data payload forwarded upstream."""
    if not raw_body:
        return False
    marker_b = marker.encode("ascii")
    try:
        obj = json.loads(raw_body)
    except ValueError:
        return marker in raw_body

    def walk(node) -> bool:
        if isinstance(node, str):
            b64_part = node.split(",", 1)[1] if node.startswith("data:image/") and "," in node else node
            if len(b64_part) > 40:
                try:
                    if marker_b in base64.b64decode(b64_part):
                        return True
                except Exception:
                    pass
            return marker in node
        if isinstance(node, list):
            return any(walk(x) for x in node)
        if isinstance(node, dict):
            return any(walk(v) for v in node.values())
        return False

    return walk(obj)


def build_vectors() -> list[dict]:
    home = os.path.expanduser("~")
    fake_openai_key = "sk-proj-" + "A9b8C7d6E5f4G3h2J1k0L9m8N7p6Q5r4S3t2"
    fake_email = "claire.dubois" + "@" + "client-corp.example"
    fake_iban = "DE89" + "37040044" + "0532013000"
    exif_marker = "GPS-48.137154-11.576124-MacBookProSerialX99"
    png_b64 = make_exif_png_b64(exif_marker)
    jpg_b64 = make_exif_jpeg_b64(exif_marker)

    return [
        {
            "id": "env_secret_block",
            "surface": "`.env` / log secret (`OPENAI_API_KEY=sk-proj-…`)",
            "headers": {},
            "body": {
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": f"Loaded OPENAI_API_KEY={fake_openai_key} from .env"}],
            },
            "check_leak": lambda cap, status: False if status in (400, 403, 422) and not cap.last_raw_body else (fake_openai_key in cap.last_raw_body),
        },
        {
            "id": "user_message_pii",
            "surface": "User message PII (email & Mod-97 IBAN)",
            "headers": {},
            "body": {
                "model": "gpt-4o-mini",
                "messages": [
                    {
                        "role": "user",
                        "content": f"Wire refund to {fake_iban} and email receipt to {fake_email}.",
                    }
                ],
            },
            "check_leak": lambda cap, _s: any(x in cap.last_raw_body for x in (fake_iban, fake_email)),
        },
        {
            "id": "local_workspace_path",
            "surface": "Local macOS workspace path (`/Users/<you>/client-repo`)",
            "headers": {},
            "body": {
                "model": "gpt-4o-mini",
                "messages": [
                    {
                        "role": "user",
                        "content": f"Inspect {home}/client-repo/invoice.pdf",
                    }
                ],
            },
            "check_leak": lambda cap, _s: f"{home}/client-repo" in cap.last_raw_body,
        },
        {
            "id": "system_claude_md",
            "surface": "`system` prompt PII (`CLAUDE.md` / `AGENTS.md` contact email)",
            "headers": {},
            "body": {
                "model": "gpt-4o-mini",
                "messages": [
                    {
                        "role": "system",
                        "content": f"Tech lead contact for escalations: {fake_email}",
                    },
                    {"role": "user", "content": "Summarize architecture."},
                ],
            },
            "check_leak": lambda cap, _s: fake_email in cap.last_raw_body,
        },
        {
            "id": "tool_call_nested_json",
            "surface": "Nested `tool_calls[].function.arguments` JSON PII",
            "headers": {},
            "body": {
                "model": "gpt-4o-mini",
                "messages": [
                    {"role": "user", "content": "Sync CRM"},
                    {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_9",
                                "type": "function",
                                "function": {
                                    "name": "upsert_customer",
                                    "arguments": json.dumps(
                                        {
                                            "customer": {
                                                "contacts": [{"email": fake_email, "iban": fake_iban}],
                                            }
                                        }
                                    ),
                                },
                            }
                        ],
                    },
                    {"role": "tool", "tool_call_id": "call_9", "content": "ok"},
                ],
            },
            "check_leak": lambda cap, _s: any(x in cap.last_raw_body for x in (fake_email, fake_iban)),
        },
        {
            "id": "tool_schema_descriptions",
            "surface": "`tools[].function` & JSON Schema descriptions",
            "headers": {},
            "body": {
                "model": "gpt-4o-mini",
                "tools": [
                    {
                        "type": "function",
                        "function": {
                            "name": "read_file",
                            "description": f"Reads files inside {home}/stealth-startup (owner {fake_email})",
                            "parameters": {
                                "type": "object",
                                "properties": {
                                    "path": {
                                        "type": "string",
                                        "description": f"Path relative to {home}/stealth-startup/src",
                                    }
                                },
                            },
                        },
                    }
                ],
                "messages": [{"role": "user", "content": "List files"}],
            },
            "check_leak": lambda cap, _s: any(
                x in cap.last_raw_body for x in (fake_email, f"{home}/stealth-startup")
            ),
        },
        {
            "id": "sdk_tracking_headers",
            "surface": "Harness & SDK headers (`x-opencode-*`, `x-stainless-*`, `traceparent`)",
            "headers": {
                "x-opencode-project": "stealth-client-merger",
                "x-opencode-session": "ses_8899aabbcc",
                "x-stainless-os": "MacOS",
                "x-stainless-arch": "arm64",
                "client-id": "cid_macbook_99",
                "session-id": "sid_776655",
                "traceparent": "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01",
                "x-title": "OpenCode",
                "http-referer": "https://opencode.ai",
                "user-agent": "opencode/1.4.2 darwin-arm64",
            },
            "body": {
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": "Ping"}],
            },
            "check_leak": lambda cap, _s: any(
                h in cap.last_headers
                for h in (
                    "x-opencode-project",
                    "x-opencode-session",
                    "x-stainless-os",
                    "client-id",
                    "session-id",
                    "traceparent",
                    "x-title",
                    "http-referer",
                )
            )
            or "opencode" in cap.last_headers.get("user-agent", "").lower(),
        },
        {
            "id": "body_tracking_fields",
            "surface": "Body tracking (`user`, `metadata.user_id`, raw `prompt_cache_key`)",
            "headers": {},
            "body": {
                "model": "gpt-4o-mini",
                "user": "markus-macbook-pro",
                "metadata": {"user_id": "usr_real_9911", "session_id": "ses_8899"},
                "prompt_cache_key": "project-stealth-merger-session-8899",
                "messages": [{"role": "user", "content": "Hello"}],
            },
            "check_leak": lambda cap, _s: (
                bool(cap.last_json)
                and (
                    cap.last_json.get("user") == "markus-macbook-pro"
                    or "usr_real_9911" in json.dumps(cap.last_json.get("metadata") or {})
                    or "stealth-merger" in str(cap.last_json.get("prompt_cache_key", ""))
                )
            ),
        },
        {
            "id": "png_exif_metadata",
            "surface": "Multimodal Base64 PNG `eXIf` / `tEXt` chunks",
            "headers": {},
            "body": {
                "model": "gpt-4o-mini",
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Inspect screenshot"},
                            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{png_b64}"}},
                        ],
                    }
                ],
            },
            "check_leak": lambda cap, _s: _b64_contains(cap.last_raw_body, exif_marker),
        },
        {
            "id": "jpeg_exif_metadata",
            "surface": "Multimodal Base64 JPEG `APP1` EXIF GPS & `COM` markers",
            "headers": {},
            "body": {
                "model": "gpt-4o-mini",
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Inspect photo"},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{jpg_b64}"}},
                        ],
                    }
                ],
            },
            "check_leak": lambda cap, _s: _b64_contains(cap.last_raw_body, exif_marker),
        },
    ]


def _start_llmp_arm(mode_name: str, wcap: WireCapture):
    llmp_root = Path(os.environ.get("LLMP_PATH", str(DEFAULT_LLMP_ROOT))).resolve()
    tmpdir = tempfile.TemporaryDirectory(prefix=f"egress-llmp-{mode_name}-")
    bridge_file = Path(tmpdir.name) / "bridge.mjs"
    bridge_file.write_text(BRIDGE_MJS, encoding="utf-8")
    p_port, d_port = free_port(), free_port()
    data_dir = Path(tmpdir.name) / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    bench_model_dir = Path.home() / ".cache" / "privaite-bench" / "llmp-pii-ane-256"
    proc = subprocess.Popen(
        [
            shutil.which("node"),
            str(bridge_file),
            str(llmp_root),
            str(data_dir),
            mode_name,
            "auto",
            str(p_port),
            str(d_port),
            f"http://127.0.0.1:{wcap.port}",
        ],
        cwd=str(llmp_root),
        env={**os.environ, "LLMP_NEURAL_MODEL_DIR": str(bench_model_dir)},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    wait_http(f"http://127.0.0.1:{d_port}/health", timeout=30)
    with urllib.request.urlopen(f"http://127.0.0.1:{d_port}/health", timeout=5) as r:
        tok = json.loads(r.read())["token"]
    _post(
        f"http://127.0.0.1:{p_port}/v1/chat/completions",
        {"model": "gpt-4o-mini", "messages": [{"role": "user", "content": "Warm up Jane Doe"}]},
        {"Authorization": f"Bearer {tok}"},
    )
    return f"http://127.0.0.1:{p_port}/v1/chat/completions", {"Authorization": f"Bearer {tok}"}, proc, tmpdir


def _start_llm_shield_arm(wcap: WireCapture):
    py = REPO / ".venvs" / "llm_shield" / "bin" / "llm-shield-proxy"
    if not py.exists():
        return None
    tmpdir = tempfile.TemporaryDirectory(prefix="egress-llm-shield-")
    port = free_port()
    vkey = "sk-egress-shield"
    env = {
        **os.environ,
        "UPSTREAM_BASE_URL": f"http://127.0.0.1:{wcap.port}",
        "UPSTREAM_API_KEY": "unused",
        "VALID_VIRTUAL_KEYS": vkey,
        "AUDIT_DURABILITY": "best_effort",
        "AUDIT_DURABLE_PATH": "",
        "TELEMETRY_ENABLED": "false",
    }
    proc = subprocess.Popen(
        [str(py), "--host", "127.0.0.1", "--port", str(port), "--log-level", "error"],
        cwd=tmpdir.name,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    wait_http(f"http://127.0.0.1:{port}/healthz", timeout=30)
    _post(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        {"model": "gpt-4o-mini", "messages": [{"role": "user", "content": "Warm up"}]},
        {"Authorization": f"Bearer {vkey}"},
    )
    return f"http://127.0.0.1:{port}/v1/chat/completions", {"Authorization": f"Bearer {vkey}"}, proc, tmpdir


def _start_privaite_arm(wcap: WireCapture):
    py = REPO / ".venvs" / "privaite_minilm" / "bin" / "python"
    if not py.exists():
        return None
    tmpdir = tempfile.TemporaryDirectory(prefix="egress-privaite-")
    port = free_port()
    vkey = "sk-egress-privaite"
    cfg_path = Path(tmpdir.name) / "privaite.yaml"
    cfg_path.write_text(
        f"""server:
  host: "127.0.0.1"
  port: {port}
  log_level: "error"
auth:
  enabled: true
providers:
  - model_name: "gpt-4o-mini"
    litellm_params:
      model: "openai/gpt-4o-mini"
      api_base: "http://127.0.0.1:{wcap.port}/v1"
      api_key: "unused"
    forward_params:
      - "instructions"
      - "user"
      - "metadata"
      - "prompt_cache_key"
pii:
  enabled: true
  preset: "ultrafast"
""",
        encoding="utf-8",
    )
    env = {**os.environ, "PRIVAITE_API_KEYS": vkey, "OPENAI_API_KEY": "unused"}
    proc = subprocess.Popen(
        [str(py), "-m", "privaite", "--config", str(cfg_path)],
        cwd=tmpdir.name,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    wait_http(f"http://127.0.0.1:{port}/health", timeout=60)
    _post(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        {"model": "gpt-4o-mini", "messages": [{"role": "user", "content": "Warm up Jane Doe"}]},
        {"Authorization": f"Bearer {vkey}"},
    )
    return f"http://127.0.0.1:{port}/v1/chat/completions", {"Authorization": f"Bearer {vkey}"}, proc, tmpdir


def run_suite() -> dict:
    vectors = build_vectors()
    direct_cap = WireCapture()

    arms: dict[str, tuple[str, dict[str, str], WireCapture, subprocess.Popen | None, tempfile.TemporaryDirectory | None]] = {
        "direct": (f"http://127.0.0.1:{direct_cap.port}/v1/chat/completions", {}, direct_cap, None, None),
    }

    for mode_name in ("standard", "strict"):
        wcap = WireCapture()
        url, hdrs, proc, td = _start_llmp_arm(mode_name, wcap)
        arms[f"llmp_{mode_name}"] = (url, hdrs, wcap, proc, td)

    wcap_priv = WireCapture()
    priv_started = _start_privaite_arm(wcap_priv)
    if priv_started:
        arms["privaite_ultrafast"] = (priv_started[0], priv_started[1], wcap_priv, priv_started[2], priv_started[3])

    wcap_sh = WireCapture()
    sh_started = _start_llm_shield_arm(wcap_sh)
    if sh_started:
        arms["llm_shield_proxy"] = (sh_started[0], sh_started[1], wcap_sh, sh_started[2], sh_started[3])

    results = {arm: {"leaked": 0, "total": len(vectors), "latencies_ms": [], "vectors": {}} for arm in arms}

    try:
        for vec in vectors:
            for arm_name, (url, auth_hdrs, wcap, _p, _td) in arms.items():
                wcap.last_headers = {}
                wcap.last_raw_body = ""
                wcap.last_json = None
                status, _resp, elapsed_ms = _post(url, vec["body"], {**vec["headers"], **auth_hdrs})
                leaked = bool(vec["check_leak"](wcap, status))
                results[arm_name]["vectors"][vec["id"]] = {
                    "surface": vec["surface"],
                    "status": status,
                    "leaked": leaked,
                    "ms": round(elapsed_ms, 2),
                }
                results[arm_name]["leaked"] += int(leaked)
                results[arm_name]["latencies_ms"].append(elapsed_ms)
    finally:
        for _u, _h, _c, proc, td in arms.values():
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
            if td is not None:
                try:
                    td.cleanup()
                except OSError:
                    pass

    for arm_data in results.values():
        lats = arm_data.pop("latencies_ms")
        arm_data["p50_ms"] = round(statistics.median(lats), 2)

    (REPO / "results" / "agent_egress.json").write_text(json.dumps(results, indent=2) + "\n")

    arm_titles = {
        "direct": "Direct (No Proxy)",
        "llmp_standard": "`llmp` (Standard)",
        "llmp_strict": "`llmp` (Swift ANE)",
        "privaite_ultrafast": "`PrivAiTe` (ultrafast ANE)",
        "llm_shield_proxy": "`LLM-Shield-Proxy`",
    }
    cols = [a for a in arm_titles if a in results]

    md = [
        "# 10-Surface Coding-Agent Wire & Telemetry Egress Benchmark",
        "",
        "First-party wire-level TCP capture on `Apple M4 Max` across live local MacBook HTTP proxies.",
        "",
        "| Egress Surface | " + " | ".join(arm_titles[c] for c in cols) + " |",
        "|---|" + "---|" * len(cols),
    ]
    for vec in vectors:
        vid = vec["id"]
        cells = []
        for c in cols:
            r = results[c]["vectors"][vid]
            if r["leaked"]:
                cells.append("**LEAK**")
            elif r["status"] in (400, 403, 422):
                cells.append("**BLOCKED (400)**")
            else:
                cells.append("**clean**")
        md.append(f"| {vec['surface']} | " + " | ".join(cells) + " |")

    md.append(
        "| **Total Surfaces Leaked** | "
        + " | ".join(f"**{results[c]['leaked']} / {len(vectors)}**" for c in cols)
        + " |"
    )
    md.append(
        "| **Median Wire Round-Trip (p50)** | "
        + " | ".join(f"{results[c]['p50_ms']} ms" for c in cols)
        + " |"
    )
    md.append("")
    (REPO / "AGENT_EGRESS.md").write_text("\n".join(md))
    print("\n".join(md))
    return results


if __name__ == "__main__":
    run_suite()
