"""LLM-Shield-Proxy (ninadphalak/LLM-Shield-Proxy), local edge HTTP proxy & Python Shield.

- `detect(text, lang)` runs a fresh `llm_shield_proxy.Shield()` ("balanced" default
  profile) on `text` and maps every replaced value recorded in its in-memory vault
  (`original_to_token` and `one_way_original_to_token`) back to character offsets.
- `payload(messages, lang)` runs the real `llm-shield-proxy` HTTP server on
  `127.0.0.1` in front of `Capture` (`POST /v1/chat/completions`), with telemetry
  off and ephemeral best-effort audit mode.
"""

from __future__ import annotations

import atexit
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from pbench.systems._capture import Capture, free_port, post_chat, wait_http
from pbench.systems._common import occurrences, versions

VIRTUAL_KEY = "sk-pbench-llm-shield"


class System:
    supports_payload = True

    def setup(self) -> None:
        from llm_shield_proxy import Shield

        self._shield_cls = Shield
        # Warm up engine imports once
        Shield().redact("Warm up jane.doe@example.com")

        self.tmpdir = tempfile.TemporaryDirectory(prefix="pbench-llm-shield-")
        self.capture = Capture()
        self.port = free_port()
        env = {
            **os.environ,
            "UPSTREAM_BASE_URL": f"http://127.0.0.1:{self.capture.port}",
            "UPSTREAM_API_KEY": "unused",
            "VALID_VIRTUAL_KEYS": VIRTUAL_KEY,
            "AUDIT_DURABILITY": "best_effort",
            "AUDIT_DURABLE_PATH": "",
            "TELEMETRY_ENABLED": "false",
        }
        bin_path = str(Path(sys.executable).with_name("llm-shield-proxy"))
        self.proc = subprocess.Popen(
            [bin_path, "--host", "127.0.0.1", "--port", str(self.port), "--log-level", "error"],
            cwd=self.tmpdir.name,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        atexit.register(self._cleanup)
        wait_http(f"http://127.0.0.1:{self.port}/healthz", timeout=30)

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
        if not text:
            return []
        shield = self._shield_cls()
        shield.redact(text)
        vault = shield._vault
        token_types = getattr(vault, "_token_types", {}) or {}
        spans: list[tuple[int, int, str]] = []
        seen_originals: set[str] = set()

        for orig, tok in (getattr(vault, "original_to_token", {}) or {}).items():
            if not orig or orig in seen_originals:
                continue
            seen_originals.add(orig)
            label = token_types.get(tok, "PII")
            for s, e in occurrences(text, orig):
                spans.append((s, e, label))

        for orig, tok in (getattr(vault, "one_way_original_to_token", {}) or {}).items():
            if not orig or orig in seen_originals:
                continue
            seen_originals.add(orig)
            label = token_types.get(tok, "SECRET")
            for s, e in occurrences(text, orig):
                spans.append((s, e, label))

        return sorted(set(spans))

    def payload(self, messages: list, lang: str):
        self.capture.last = None
        status, body = post_chat(
            f"http://127.0.0.1:{self.port}/v1/chat/completions",
            {"model": "gpt-4o-mini", "messages": messages},
            {"Authorization": f"Bearer {VIRTUAL_KEY}"},
        )
        if status in (400, 403, 422) and self.capture.last is None:
            try:
                err = json.loads(body)
                return {"blocked": str(err.get("detail") or err.get("error") or status)[:120]}
            except ValueError:
                return {"blocked": f"HTTP {status}"}
        if self.capture.last is None:
            return {"failed_closed": f"status {status}: {body[:160]}"}
        return self.capture.last["messages"]

    def info(self) -> dict:
        return {
            "versions": versions("llm-shield-proxy"),
            "profile": "balanced (default; Tier 1/2 deterministic patterns, Tier 3 NER off by default)",
            "changed_from_default": {"TELEMETRY_ENABLED": "false", "AUDIT_DURABILITY": "best_effort"},
        }
