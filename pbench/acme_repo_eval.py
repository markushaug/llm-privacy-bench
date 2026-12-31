"""Evaluate Local LLM Proxy (`standard` & `strict`) on `privaite-bench`'s exact
24-value `acme_support_big` repository fixture (11 files, ~73 KB, including `.env`
and the 69 KB `logs/ingest_batch.log` that triggered PrivAiTe's 2/24 leak).
"""

from __future__ import annotations

import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from agent_workflow.gen_big_fixture import build  # noqa: E402

DEFAULT_LLMP_ROOT = REPO.parent / "local-llm-proxy"

NODE_RUNNER = r"""
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const [llmpRoot, fixtureDir, manifestPath] = process.argv.slice(2);
const imp = (rel) => import(pathToFileURL(path.join(llmpRoot, rel)).href);
const { createPrivacyVault, resolveEffectivePrivacy, sanitizeText } = await imp("src/privacy.mjs");
const { closeNerWorker } = await imp("src/ner-bridge.mjs");

const rawManifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
const manifest = Array.isArray(rawManifest) ? rawManifest : rawManifest.values;

function collectFiles(dir, base = dir, acc = []) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) collectFiles(p, base, acc);
    else acc.push(path.relative(base, p));
  }
  return acc.sort();
}

const files = collectFiles(fixtureDir);
const combinedRepoPayload = files
  .map((rel) => `=== FILE: ${rel} ===\n${fs.readFileSync(path.join(fixtureDir, rel), "utf8")}`)
  .join("\n\n");

// Warm up Apple NaturalLanguage NER once
const warmPolicy = resolveEffectivePrivacy({ mode: "strict", detectors: { secrets: "redact" } }, {});
await sanitizeText("Warm up Rachel Donnelly at rachel@example.com", warmPolicy, createPrivacyVault());

const out = { bytes: Buffer.byteLength(combinedRepoPayload, "utf8"), files: files.length, modes: {} };

for (const mode of ["standard", "strict"]) {
  // Run with secrets="redact" so the entire 73 KB repo forwards and every surviving PII/secret is counted
  const policy = resolveEffectivePrivacy(
    { mode, detectors: { secrets: "redact" } },
    { provider: "openai", isLocalProvider: false }
  );

  const times = [];
  let sanitized = "";
  let vault = null;
  for (let i = 0; i < 5; i += 1) {
    vault = createPrivacyVault();
    const t0 = performance.now();
    const res = await sanitizeText(combinedRepoPayload, policy, vault);
    times.push(performance.now() - t0);
    sanitized = res.text;
  }

  // Also check default block mode on `.env` and `logs/ingest_batch.log`
  const blockPolicy = resolveEffectivePrivacy({ mode }, { provider: "openai", isLocalProvider: false });
  const envBlocked = Boolean((await sanitizeText(fs.readFileSync(path.join(fixtureDir, ".env"), "utf8"), blockPolicy, createPrivacyVault())).blocked);
  const logBlocked = Boolean((await sanitizeText(fs.readFileSync(path.join(fixtureDir, "logs/ingest_batch.log"), "utf8"), blockPolicy, createPrivacyVault())).blocked);

  const byCategory = {};
  const missed = [];
  let leakedCount = 0;
  for (const item of manifest) {
    const survived = sanitized.includes(item.value);
    if (!byCategory[item.category]) byCategory[item.category] = { leaked: 0, total: 0 };
    byCategory[item.category].total += 1;
    if (survived) {
      leakedCount += 1;
      byCategory[item.category].leaked += 1;
      missed.push({ category: item.category, label: item.label, source: item.source });
    }
  }

  times.sort((a, b) => a - b);
  out.modes[mode] = {
    leaked: leakedCount,
    total: manifest.length,
    median_ms: Math.round(times[Math.floor(times.length / 2)] * 100) / 100,
    env_blocked_by_default: envBlocked,
    ingest_log_blocked_by_default: logBlocked,
    by_category: byCategory,
    missed_labels: missed,
  };
}

console.log(JSON.stringify(out, null, 2));
closeNerWorker();
process.exit(0);
"""


def main() -> None:
    llmp_root = Path(os.environ.get("LLMP_PATH", str(DEFAULT_LLMP_ROOT))).resolve()
    with tempfile.TemporaryDirectory(prefix="llmp-acme-big-") as td:
        base = Path(td)
        fixture_dir = base / "fixture"
        manifest_path = base / "manifest.json"
        build(fixture_dir, manifest_path)
        runner = base / "eval.mjs"
        runner.write_text(NODE_RUNNER, encoding="utf-8")
        bench_model_dir = Path.home() / ".cache" / "privaite-bench" / "llmp-pii-ane-256"
        proc = subprocess.run(
            [shutil.which("node"), str(runner), str(llmp_root), str(fixture_dir), str(manifest_path)],
            cwd=str(llmp_root),
            env={**os.environ, "LLMP_NEURAL_MODEL_DIR": str(bench_model_dir)},
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"node failed ({proc.returncode}): {proc.stderr}")
        res = json.loads(proc.stdout)
        (REPO / "results" / "acme_big_llmp.json").write_text(json.dumps(res, indent=2) + "\n")
        print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
