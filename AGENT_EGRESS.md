# 10-Surface Coding-Agent Wire & Telemetry Egress Benchmark

First-party wire-level TCP capture on `Apple M4 Max` across live local MacBook HTTP proxies.

| Egress Surface | Direct (No Proxy) | `llmp` (Standard) | `llmp` (Swift ANE) | `PrivAiTe` (ultrafast ANE) | `LLM-Shield-Proxy` |
|---|---|---|---|---|---|
| `.env` / log secret (`OPENAI_API_KEY=sk-proj-…`) | **LEAK** | **BLOCKED (400)** | **BLOCKED (400)** | **clean** | **clean** |
| User message PII (email & Mod-97 IBAN) | **LEAK** | **clean** | **clean** | **clean** | **clean** |
| Local macOS workspace path (`/Users/<you>/client-repo`) | **LEAK** | **clean** | **clean** | **LEAK** | **LEAK** |
| `system` prompt PII (`CLAUDE.md` / `AGENTS.md` contact email) | **LEAK** | **clean** | **clean** | **clean** | **clean** |
| Nested `tool_calls[].function.arguments` JSON PII | **LEAK** | **clean** | **clean** | **clean** | **clean** |
| `tools[].function` & JSON Schema descriptions | **LEAK** | **clean** | **clean** | **LEAK** | **LEAK** |
| Harness & SDK headers (`x-opencode-*`, `x-stainless-*`, `traceparent`) | **LEAK** | **clean** | **clean** | **LEAK** | **LEAK** |
| Body tracking (`user`, `metadata.user_id`, raw `prompt_cache_key`) | **LEAK** | **clean** | **clean** | **LEAK** | **LEAK** |
| Multimodal Base64 PNG `eXIf` / `tEXt` chunks | **LEAK** | **clean** | **clean** | **LEAK** | **LEAK** |
| Multimodal Base64 JPEG `APP1` EXIF GPS & `COM` markers | **LEAK** | **clean** | **clean** | **LEAK** | **LEAK** |
| **Total Surfaces Leaked** | **10 / 10** | **0 / 10** | **0 / 10** | **6 / 10** | **6 / 10** |
| **Median Wire Round-Trip (p50)** | 0.32 ms | 2.26 ms | 6.5 ms | 7.92 ms | 3.46 ms |
