# On-Device LLM & Coding-Agent Privacy Benchmark (`llm-privacy-bench`)

**A first-party, reproducible empirical evaluation of 16 on-device PII and secret redaction systems on Apple Silicon** — spanning local HTTP proxies, agent guardrails, NLP libraries, and open-weight token/span classifiers — executed end-to-end on a single **`Apple M4 Max` (36 GB unified memory)** across **1,407 public documents (1.97M characters, 7 European languages)**, **1,272 structured OpenAI-protocol agent requests**, a **73.8 KB seeded multi-file repository (`24` ground-truth credentials & PII values)**, and **10 wire-level coding-agent egress surfaces**.

> **Experimental Scope & Provenance:** Unlike cloud DLP or Kubernetes gateway benchmarks, `llm-privacy-bench` evaluates systems operable **100% locally at the edge on a developer laptop** in front of `Claude Code`, `Codex`, `OpenCode`, `Cursor`, and local SDKs. Every span offset, paired bootstrap interval, TCP wire capture, and latency distribution in `results/runs/` was executed first-party from scratch on the same `Apple M4 Max` host (zero borrowed baseline files). Corpus selection hashes and character-level bootstrap scoring build upon the MIT-licensed [`crp4222/privaite-bench`](https://github.com/crp4222/privaite-bench) protocol; full attributions in [CREDITS.md](CREDITS.md).

<p align="center">
  <img src="figures/fig1_pareto_frontier.svg" alt="Figure 1: On-Device Accuracy-Latency Pareto Frontier on Apple M4 Max (14 Text Systems)" width="940">
</p>

## Abstract

Deploying autonomous coding agents (`Claude Code`, `Codex`, `OpenCode`, `Cursor`) and LLM SDKs against external inference APIs introduces two distinct data-exfiltration channels: **(i) semantic & structured identifiers** (personal names, addresses, payment instruments, government/record IDs, and credentials) embedded across user messages, `system` prompts, and nested `tool_calls`, and **(ii) protocol-level telemetry & metadata leaks** (local `/Users/<user>/…` filesystem paths, `tools` JSON Schema workspace descriptions, SDK fingerprint headers, JSON body tracking fields, and multimodal Base64 image EXIF/XMP metadata).

We evaluate 16 local edge redaction systems sequentially under controlled single-worker conditions on an `Apple M4 Max` (36 GB). Our empirical results establish four findings:

1. **Accuracy–Latency Pareto Dominance (`Figure 1`, `Table 2`):** Coupling a native Swift CoreML FP16 token classifier on the **Apple Neural Engine** (`crp4222/privaite-pii-minilm` backbone; Wang et al., 2020) with **Marginalized BIO + Asymmetric Bayes risk decoding ($\tau_{\text{direct}} = 0.34$)** and **deterministic checksum/citation grammar** (`Local LLM Proxy, Strict · Swift CoreML ANE`) masks **95.9% `[95%, 97%]`** of direct identifiers at **90.3% character precision** ($F_2 = \mathbf{90.6\%}$) with a median latency of **2.5 ms per document** — outperforming the strongest Python/ONNX baseline (`PrivAiTe 0.8.5 minilm`, `90.4%`, `86.0%` precision, `11 ms` p50) by **+5.5 percentage points** in recall ($p < 0.001$, paired bootstrap, $B=2,000$) and **+4.3 pp** in precision at **4.4× lower latency**, while executing **2.0× faster** than Python `coremltools` on the identical Neural Engine (`PrivAiTe ultrafast`, `4.9 ms` p50).
2. **Zero-Weight Native OS Baselines (`Table 4`):** With **0 MB of external model weights**, `Local LLM Proxy (macOS NaturalLanguage · 0 MB)` masks **43.7%** of direct identifiers (**57.7%** on real human prose; **84.7%** on `TAB` court judgments) in **2.1 ms**, outperforming `ProtectAI LLM Guard` (`41.3%` at `67 ms`, DeBERTa-v3 + PyTorch) and `LLM-Shield-Proxy` (`19.6%` at `1.0 ms`, `0.0%` on real human prose). Pure checksum/regex validation (`Local LLM Proxy, Standard`) achieves **99.2% character precision** (#1 across all 16 systems) in **0.2 ms**.
3. **Protocol-Level Agent Carrier Vulnerabilities (`Figure 3`, `Table 5`):** Across `1,272` OpenAI-protocol requests spanning six structural carriers, widely deployed guardrails (`LiteLLM + Presidio`, `DataFog`, `LangChain PIIMiddleware`) fail to traverse `tool_calls[].function.arguments` (**99.9%–100.0% direct-identifier leak rate**). `Local LLM Proxy (Swift ANE)` achieves the lowest leak rate across all six carriers (**1.5%–1.8%**) with **100.0% request-shape and tool-JSON validity**.
4. **Wire-Level Telemetry & Multimodal Egress (`Table 7`):** Live localhost TCP socket captures across 10 coding-agent egress vectors show that while `PrivAiTe` and `LLM-Shield-Proxy` sanitize standard message/system/tool-call PII (`4 / 10` vectors clean), both leak **6 / 10 surfaces** (filesystem paths, `tools` JSON Schema descriptions, SDK tracking headers, body tracking identifiers, and Base64 PNG/JPEG EXIF chunks), whereas `Local LLM Proxy` leaks **0 / 10**.

---

## 1. Benchmark Corpora & Formal Evaluation Protocol

### 1.1 Public Corpus Taxonomy (`Table 1`)

To avoid single-domain synthetic bias, evaluation spans **seven exhaustively annotated public corpora** (`1,407` documents, `1.97M` characters, `4,376` direct-identifier spans and `8,482` quasi-identifier spans across **7 languages**: `en, fr, de, es, it, pt, nl`). Raw archives are fetched directly from upstream publishers and verified against pinned commit revisions and SHA-256 digests (`pbench/sources.py`).

**Table 1.** Composition, annotation provenance, and out-of-distribution (`OOD`) status of evaluated public corpora.

| Corpus | Provenance & Domain | Text Modality | Annotation Protocol | Docs | Chars | Languages | Direct Spans | Quasi Spans | Backbone Status | License |
|---|---|---|---|---:|---:|---|---:|---:|---|---|
| [**TAB**](https://huggingface.co/datasets/ildpil/text-anonymization-benchmark) *(Pilán et al., 2022)* | European Court of Human Rights judgments | **Real human prose** | Law students (quality-checked) | 127 | 647.6K | `en` | 378 *(240 PER, 137 CODE, 1 ORG)* | 5,006 | **Strictly Unseen (OOD)** | MIT |
| [**Privy**](https://huggingface.co/datasets/beki/privy) | Structured API payloads, traces & JSON | Synthetic JSON/API | Generator ground-truth spans | 300 | 84.6K | `en` | 236 | 257 | **Strictly Unseen (OOD)** | MIT |
| [**MAPA EUR-Lex**](https://huggingface.co/datasets/joelniklaus/mapa) *(Gianola et al., 2020; Arranz et al., 2022)* | European Union court decisions & legal acts | **Real human prose** | Human legal annotators (MAPA) | 190 | 698.7K | `de en es fr it nl pt` | 357 | 1,301 | Generator family `†` | CC BY 4.0 |
| [**Gretel Finance**](https://huggingface.co/datasets/gretelai/synthetic_pii_finance_multilingual) | Multilingual banking, IBAN, tax & wire records | Synthetic financial | Generator ground-truth spans | 180 | 215.4K | `de en es fr it nl` | 703 | 469 | Generator family `†` | Apache 2.0 |
| [**Nemotron-PII**](https://huggingface.co/datasets/nvidia/Nemotron-PII) *(Steier et al., 2025)* | 50+ industry verticals (structured & free text) | Synthetic enterprise | Generator ground-truth spans | 200 | 192.8K | `en` | 895 | 776 | Generator family `†` | CC BY 4.0 |
| [**OpenPII 1M**](https://huggingface.co/datasets/ai4privacy/pii-masking-openpii-1m) | Correspondence, HR forms & customer tickets | Synthetic multilingual | Generator ground-truth spans | 210 | 91.9K | `de en es fr it nl pt` | 1,053 | 590 | Generator family `†` | CC BY 4.0 |
| [**Gretel EN v1**](https://huggingface.co/datasets/gretelai/gretel-pii-masking-en-v1) | 30+ document categories (medical, legal, SaaS) | Synthetic prose | Generator ground-truth spans | 200 | 43.5K | `en` | 754 | 83 | Generator family `†` | Apache 2.0 |

### 1.2 Formal Metrics & Statistical Inference

Let a document $d$ of length $N_d$ have gold entity spans $\mathcal{G}_d = \mathcal{G}_d^{\text{dir}} \cup \mathcal{G}_d^{\text{quasi}}$ and system-predicted masked character indicator $m_d(i) \in \{0, 1\}$ for character index $i \in \{0, \dots, N_d - 1\}$:

1. **Strict All-Character Direct-Identifier Recall ($R_{\text{direct}}$):** Following Pilán et al. (2022), a direct identifier span $g = [s, e) \in \mathcal{G}_d^{\text{dir}}$ is protected iff **every non-whitespace character** in $g$ is masked (a partially redacted name or card number remains re-identifying and scores $0$):
   $$\text{Protected}(g) = \mathbb{I}\left[\forall i \in [s, e) : c_i \notin \mathcal{W} \implies m_d(i) = 1\right], \qquad R_{\text{direct}}(c) = \frac{\sum_{d \in c} \sum_{g \in \mathcal{G}_d^{\text{dir}}} \text{Protected}(g)}{\sum_{d \in c} |\mathcal{G}_d^{\text{dir}}|}$$
2. **Label-Agnostic Character Recall ($R_{\text{char}}$), Precision ($P_{\text{char}}$) & $F_2$:** Because redaction systems employ heterogeneous taxonomies (`EMAIL_ADDRESS` vs. `CONTACT`, `US_SSN` vs. `GOV_ID`), character-level overlap evaluates masking fidelity independent of tag naming across all non-whitespace characters $\tilde{N}_d$:
   $$P_{\text{char}}(c) = \frac{\sum_{d \in c} \sum_{i \notin \mathcal{W}} m_d(i)\,\mathbb{I}[i \in \mathcal{G}_d]}{\sum_{d \in c} \sum_{i \notin \mathcal{W}} m_d(i)}, \qquad F_2(c) = \frac{(1 + 2^2)\,P_{\text{char}}(c)\,R_{\text{char}}(c)}{2^2 P_{\text{char}}(c) + R_{\text{char}}(c)}$$
3. **Macro Aggregation & Paired Bootstrap ($B = 2,000$):** Multi-corpus metrics are unweighted macro means $\bar{M} = \frac{1}{|\mathcal{C}|} \sum_{c \in \mathcal{C}} M(c)$ so large corpora do not dominate smaller ones. Two-sided 95% confidence intervals and statistical-tie indicators (`=`) against rank `#1` are computed via $B = 2,000$ paired document-level bootstrap resamples stratified by corpus (Efron & Tibshirani, 1993; `SEED = 20261023`, `pbench/score.py`).

---

## 2. First-Party MacBook Evaluation (`Apple M4 Max`, 36 GB, `N = 1,407` Docs)

### 2.1 Multi-Corpus Text Leaderboard (`Table 2`)

All 14 text-capable systems were executed sequentially on an unloaded `Apple M4 Max` (36 GB RAM, macOS, `OMP_NUM_THREADS=8` for CPU runtimes, `MLComputeUnits.cpuAndNeuralEngine` for CoreML ANE runtimes, preceded by one untimed warm-up call per language; `pbench/worker.py`).

**Table 2.** Macro-averaged direct-identifier recall (95% bootstrap CIs), human-prose subset (`TAB` + `MAPA`), character recall, precision, $F_2$, and median per-document latency (`p50`).

<!-- HEADLINE:START -->
| # | System | Kind | Direct identifiers fully masked | Real text only | Char recall | Precision | F2 | Latency p50 |
|---:|---|---|---|---|---|---|---|---|
| 1 | [Local LLM Proxy (Strict · Swift CoreML ANE)](https://github.com/markushaug/local-llm-proxy) | request integration | 95.9% <sub>[95%, 97%]</sub> | 96.8% <sub>[95%, 98%]</sub> | 90.9% | 90.3% | 90.6% | 2.5 ms |
| 2 | [PrivAiTe 0.8.5 (minilm · ONNX CPU + Presidio)](https://github.com/crp4222/PrivAiTe) | request integration | 90.4% <sub>[89%, 92%]</sub> | 79.1% <sub>[76%, 82%]</sub> | 91.0% | 86.0% | 89.8% | 11 ms |
| 3 | [PrivAiTe MiniLM (ONNX CPU model alone)](https://huggingface.co/crp4222/privaite-pii-minilm) | model | 90.2% <sub>[89%, 91%]</sub> | 78.8% <sub>[76%, 82%]</sub> | 90.0% | 91.2% | 90.1% | 8.5 ms |
| 4 | [PrivAiTe 0.8.5 (ultrafast · Python CoreML ANE)](https://github.com/crp4222/PrivAiTe) | request integration | 90.1% <sub>[89%, 91%]</sub> | 78.5% <sub>[75%, 81%]</sub> | 90.2% | 89.4% | 89.8% | 4.9 ms |
| 5 | [NVIDIA GLiNER-PII](https://huggingface.co/nvidia/gliner-PII) | model | 79.3% <sub>[78%, 81%]</sub> | 81.8% <sub>[79%, 85%]</sub> | 79.2% | 71.9% | 76.1% | 188 ms |
| 6 | [GLiNER multi-PII v1](https://huggingface.co/urchade/gliner_multi_pii-v1) | model | 76.1% <sub>[74%, 78%]</sub> | 73.1% <sub>[69%, 76%]</sub> | 76.8% | 63.7% | 72.1% | 79 ms |
| 7 | [Microsoft Presidio 2.2.364](https://github.com/microsoft/presidio) | library | 58.4% <sub>[56%, 60%]</sub> | 64.8% <sub>[61%, 69%]</sub> | 57.7% | 70.4% | 59.5% | 8.2 ms |
| 8 | [PrivAiTe 0.8.5 (light · Presidio + spaCy)](https://github.com/crp4222/PrivAiTe) | request integration | 47.3% <sub>[45%, 49%]</sub> | 46.8% <sub>[42%, 51%]</sub> | 61.2% | 63.2% | 60.5% | 8.9 ms |
| 9 | [Local LLM Proxy (macOS NaturalLanguage · 0 MB)](https://github.com/markushaug/local-llm-proxy) | request integration | 43.7% <sub>[42%, 46%]</sub> | 57.7% <sub>[53%, 62%]</sub> | 28.2% | 74.8% | 32.1% | 2.1 ms |
| 10 | [ProtectAI LLM Guard 0.3.16 (Anonymize)](https://github.com/protectai/llm-guard) | library | 41.3% <sub>[39%, 43%]</sub> | 29.0% <sub>[24%, 34%]</sub> | 29.3% | 60.6% | 30.4% | 67 ms |
| 11 | [LLM-Shield-Proxy (local HTTP proxy)](https://github.com/ninadphalak/LLM-Shield-Proxy) | request integration | 19.6% <sub>[18%, 21%]</sub> | 0.0% <sub>[0%, 0%]</sub> | 17.6% | 88.9% | 20.4% | 1.0 ms |
| 12 | [DataFog 4.9 (+ LiteLLM guardrail)](https://github.com/DataFog/datafog-python) | request integration | 17.6% <sub>[16%, 19%]</sub> | 0.0% <sub>[0%, 0%]</sub> | 17.4% | 87.9% | 20.3% | 0.1 ms |
| 13 | [Local LLM Proxy (Standard · Checksum/Regex)](https://github.com/markushaug/local-llm-proxy) | request integration | 17.4% <sub>[16%, 19%]</sub> | 18.0% <sub>[16%, 20%]</sub> | 11.6% | 99.2% | 13.9% | 0.2 ms |
| 14 | [LangChain 1.4 PIIMiddleware](https://docs.langchain.com/oss/python/langchain/middleware) | request integration | 7.0% <sub>[6%, 8%]</sub> | 0.0% <sub>[0%, 0%]</sub> | 10.1% | 72.4% | 12.0% | 0.0 ms |
<!-- HEADLINE:END -->

<p align="center">
  <img src="figures/fig2_corpora_ood_breakdown.svg" alt="Figure 2: Out-of-Distribution vs In-Distribution Recall and Macro Precision" width="940">
</p>

### 2.2 Out-of-Distribution (`OOD`) vs. In-Distribution (`†`) Generalization (`Table 3`)

Neural detectors trained on public PII datasets benefit from distributional familiarity when evaluated on held-out test splits from the same generator families (marked `†`). **Table 3** partitions performance into **strictly unseen OOD corpora (`TAB` + `Privy`, 427 documents)** versus in-distribution generator families:

**Table 3.** Out-of-distribution generalization (`TAB` + `Privy`) vs. in-distribution performance (`†`) and tail latency (`p95`).

| System (Executed on `Apple M4 Max`) | Unseen `TAB` (Real Legal) | Unseen `Privy` (API/JSON) | **OOD Macro Mean** | In-Distribution Mean (`†`) | Macro Precision | `p50` / Doc | `p95` / Doc |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Local LLM Proxy (`Strict · Swift ANE`)** | **98.9%** | **92.8%** | **95.9%** | **95.9%** `†` | **90.3%** | **2.5 ms** | **13 ms** |
| NVIDIA GLiNER-PII *(PyTorch CPU)* | 74.6% | 83.1% | 78.8% | 79.6% `†` | 71.9% | 188 ms | 1,213 ms |
| PrivAiTe 0.8.5 (`minilm · ONNX + Presidio`) | 64.0% | 92.8% | 78.4% | 95.2% `†` | 86.0% | 11 ms | 78 ms |
| PrivAiTe 0.8.5 (`ultrafast · Python ANE`) | 63.5% | 92.8% | 78.1% | 94.9% `†` | 89.4% | 4.9 ms | 30 ms |
| Local LLM Proxy (`macOS NaturalLanguage · 0 MB`) | 84.7% | 42.4% | 63.5% | 35.8% | 74.8% | 2.1 ms | 15 ms |
| Microsoft Presidio 2.2.364 *(7-lang spaCy)* | 63.0% | 49.2% | 56.1% | 59.3% | 70.4% | 8.2 ms | 53 ms |
| ProtectAI LLM Guard 0.3.16 *(DeBERTa)* | 33.9% | 47.9% | 40.9% | 41.5% `†` | 60.6% | 67 ms | 232 ms |
| LLM-Shield-Proxy *(default `balanced`)* | 0.0% | 30.1% | 15.0% | 21.4% | 88.9% | 1.0 ms | 2.6 ms |

Complete per-corpus, per-entity-type, and per-language breakdowns across all 16 systems: [**RESULTS.md**](RESULTS.md).

---

## 3. Architectural & Probabilistic Ablation Study

### 3.1 Marginalized BIO & Asymmetric Bayes Decision Rule

In $K = 31$ BIO token classification (`0 = O`, plus $|\mathcal{E}| = 15$ consecutive $(\text{B-}e, \text{I-}e)$ pairs), boundary uncertainty splits an entity's posterior probability across its begin and inside states:
$$P(E = e \mid \mathbf{x}, t) = P(y_t = \text{B-}e \mid \mathbf{x}) + P(y_t = \text{I-}e \mid \mathbf{x}), \qquad e^* = \arg\max_{e \in \mathcal{E}} P(E = e \mid \mathbf{x}, t)$$
Under standard 31-way `argmax`, class $\text{O}$ wins whenever $P(y_t = \text{O}) > \max(P(\text{B-}e^*), P(\text{I-}e^*))$ — even when $P(E = e^*) > P(y_t = \text{O})$ (e.g., $P(\text{B})=0.27, P(\text{I})=0.26 \implies P(E)=0.53 > P(\text{O})=0.42$). Furthermore, under reversible session pseudonymization with streaming SSE rehydration, false negatives (irreversible data leaks) incur higher cost than false positives ($eta = 2 \implies 4:1$ recall-to-precision weighting). Applying an asymmetric Bayes threshold $\tau_{\text{direct}} = 0.34$ to the 9 direct-identifier classes while keeping quasi-identifiers at $P(E = e^*) > P(y_t = \text{O})$ recovers boundary-split spans without sacrificing precision.

### 3.2 Component Ablation (`Table 4`)

**Table 4.** Stepwise ablation on `Apple M4 Max` across all `1,407` documents (`pbench/score.py`).

| Configuration | Direct Masked (All) | `TAB` (Unseen Legal) | `Gretel Fin` (6 Langs) | `MAPA` (7 Langs) | Macro Precision | $F_2$ Score | `p50` Latency | Component Isolated |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| **A0: `llmp_standard` (Deterministic, 0 MB)** | 17.4% | 36.0% *(136/137 CODE)* | 8.5% | 0.0% | **99.2%** | 13.9% | **0.2 ms** | Luhn, Mod-97 IBAN, entropy/context secrets, E.164/NANP phones, IPv4/v6/MAC, case dockets |
| **A1: `llmp_apple` (+ macOS `NaturalLanguage`, 0 MB)** | 43.7% | 84.7% | 34.4% | 30.8% | 74.8% | 32.1% | 2.1 ms | Built-in macOS `NLTagger` + `NSDataDetector` (zero external model weights) |
| **A2: Pure-Swift CoreML ANE (31-way `argmax`)** | 90.1% | 63.5% *(238/240 PER, 2/137 CODE)* | 81.8% | 93.6% | 91.1% | 90.1% | 2.6 ms | Pure-Swift SentencePiece Unigram Viterbi Trie + FP16 `pilot_ane_256` on ANE |
| **A3: + Marginalized BIO + Coref ($P(E)>P(\text{O})$)** | 90.2% | 63.5% | 82.2% | 93.8% | 91.0% | 90.1% | 2.6 ms | Sums $P(\text{B-}e)+P(\text{I-}e)$ vs. $P(\text{O})$ + neural-prior-guarded ($P(\text{PER})\ge 0.04$) document coref |
| **A3b: + Asymmetric Bayes ($\tau_{\text{direct}}=0.34$, *no docket rule*)** | **90.9%** | 63.8% | **85.6%** *(327/413 PER)* | **94.7%** | **90.3%** | **90.2%** | 2.5 ms | **Surpasses `#2` (`90.4%`) purely via probabilistic Bayes risk ($eta=2$) without docket rules** |
| **A4: Full `llmp_strict` (+ Hybrid Citation/Checksum Fusion)** | **95.9%** | **98.9%** *(238/240 PER, 136/137 CODE)* | **85.6%** | **94.7%** | **90.3%** | **90.6%** | **2.5 ms** | **Fuses A3b neural posteriors with A0 deterministic checksum & formal docket grammar** |

---

## 4. Protocol-Level Agent Carriers & Live Wire Egress

### 4.1 Structured OpenAI Request Carriers (`Table 5`, `N = 1,272` Requests)

Each sampled document record (`212` records $\times$ `6` protocol carriers = `1,272` requests) is embedded verbatim into six OpenAI request locations (`user_text`, `multimodal_text`, `system_prompt`, `tool_call_args`, `tool_call_nested`, `tool_result`) and transmitted through each gateway (`pbench/structured.py`).

<p align="center">
  <img src="figures/fig3_agent_carriers_heatmap.svg" alt="Figure 3: Protocol-Level Agent Carrier Leak Matrix" width="940">
</p>

**Table 5.** Share of direct-identifier values leaked to the upstream provider per OpenAI request carrier (lower is better) and structural request integrity.

<!-- STRUCTURED:START -->
| System | User message | Multimodal part | System prompt | Tool-call arguments | Nested arguments | Tool result | Requests kept intact | Blocked | Failed closed |
|---|---|---|---|---|---|---|---|---|---|
| [Local LLM Proxy (Strict · Swift CoreML ANE)](https://github.com/markushaug/local-llm-proxy) | 1.8% | 1.8% | 1.8% | 1.8% | 1.5% | 1.5% | 100.0% | 0 | 0 |
| [PrivAiTe 0.8.5 (minilm · ONNX CPU + Presidio)](https://github.com/crp4222/PrivAiTe) | 2.1% | 2.1% | 1.9% | 2.5% | 2.2% | 2.1% | 100.0% | 0 | 0 |
| [PrivAiTe 0.8.5 (ultrafast · Python CoreML ANE)](https://github.com/crp4222/PrivAiTe) | 2.2% | 2.2% | 2.1% | 2.8% | 2.4% | 2.2% | 100.0% | 0 | 0 |
| [PrivAiTe 0.8.5 (light · Presidio + spaCy)](https://github.com/crp4222/PrivAiTe) | 38.2% | 38.2% | 38.5% | 37.9% | 36.7% | 38.2% | 100.0% | 0 | 0 |
| [LiteLLM 1.104 + Microsoft Presidio guardrail](https://docs.litellm.ai/docs/proxy/guardrails/pii_masking_v2) | 27.0% | 27.0% | 26.7% | 100.0% | 99.9% | 27.0% | 100.0% | 0 | 0 |
| [Local LLM Proxy (macOS NaturalLanguage · 0 MB)](https://github.com/markushaug/local-llm-proxy) | 60.5% | 60.5% | 60.5% | 60.3% | 60.2% | 60.3% | 100.0% | 0 | 0 |
| [LiteLLM 1.104 (built-in content filter)](https://docs.litellm.ai/docs/proxy/guardrails/litellm_content_filter) | 64.6% | 64.6% | 64.6% | 64.6% | 64.5% | 64.6% | 100.0% | 0 | 0 |
| [LLM-Shield-Proxy (local HTTP proxy)](https://github.com/ninadphalak/LLM-Shield-Proxy) | 68.6% | 68.6% | 68.6% | 68.8% | 68.5% | 68.6% | 100.0% | 0 | 0 |
| [DataFog 4.9 (+ LiteLLM guardrail)](https://github.com/DataFog/datafog-python) | 68.9% | 68.9% | 68.9% | 100.0% | 99.9% | 68.9% | 100.0% | 0 | 0 |
| [Local LLM Proxy (Standard · Checksum/Regex)](https://github.com/markushaug/local-llm-proxy) | 82.8% | 82.8% | 82.8% | 82.8% | 82.6% | 82.8% | 100.0% | 0 | 0 |
| [LangChain 1.4 PIIMiddleware](https://docs.langchain.com/oss/python/langchain/middleware) | 89.2% | 89.2% | 100.0% | 100.0% | 99.9% | 89.2% | 100.0% | 0 | 0 |
<!-- STRUCTURED:END -->

### 4.2 Seeded Multi-File Repository (`Table 6`, `acme_support_big`, 73.8 KB, 24 Ground-Truth Values)

**Table 6.** Full-repository evaluation (`python -m pbench.acme_repo_eval`) across 12 files (`.env`, `customers.json`, support docs, and a 69 KB / 465-line `ingest_batch.log` carrying `presented_key=...` and `smtp_secret=...` log entries).

| System / Configuration | Default Secret Policy | Values Leaked (Full-Repo Redaction Pass) | Median Scrub Time (73.8 KB) |
|---|---|---:|---:|
| Direct Unprotected Baseline | None | `24 / 24` leaked | — |
| `Local LLM Proxy (Standard)` | **Blocks `.env` & log (`HTTP 400`)** | `0 / 17` structured secrets & PII (`7` prose names/address) | **1.8 ms** |
| **`Local LLM Proxy (Strict · Swift ANE)`** | **Blocks `.env` & log (`HTTP 400`)** | **`0 / 24` leaked (`100.0%` across all 8 categories)** | **25.3 ms** |

### 4.3 10-Surface Coding-Agent Wire & Telemetry Egress (`Table 7`)

**Table 7.** First-party TCP socket capture (`python -m pbench.agent_egress`) across live local HTTP proxy servers (`AGENT_EGRESS.md`).

| Egress Vector | Direct (No Proxy) | `llmp` (Standard) | `llmp` (Swift ANE) | `PrivAiTe` (ultrafast ANE) | `LLM-Shield-Proxy` |
|---|---|---|---|---|---|
| 1. `.env` / log secret (`OPENAI_API_KEY=sk-proj-…`) | **LEAK** | **BLOCKED (400)** | **BLOCKED (400)** | **clean** | **clean** |
| 2. User message PII (email & Mod-97 IBAN) | **LEAK** | **clean** | **clean** | **clean** | **clean** |
| 3. Local macOS workspace path (`/Users/<you>/client-repo`) | **LEAK** | **clean** | **clean** | **LEAK** | **LEAK** |
| 4. `system` prompt PII (`CLAUDE.md` / `AGENTS.md` contact email) | **LEAK** | **clean** | **clean** | **clean** | **clean** |
| 5. Nested `tool_calls[].function.arguments` JSON PII | **LEAK** | **clean** | **clean** | **clean** | **clean** |
| 6. `tools[].function` & JSON Schema parameter descriptions | **LEAK** | **clean** | **clean** | **LEAK** | **LEAK** |
| 7. Harness & SDK headers (`x-opencode-*`, `x-stainless-*`, `traceparent`) | **LEAK** | **clean** | **clean** | **LEAK** | **LEAK** |
| 8. Body tracking (`user`, `metadata.user_id`, raw `prompt_cache_key`) | **LEAK** | **clean** | **clean** | **LEAK** | **LEAK** |
| 9. Multimodal Base64 PNG `eXIf` / `tEXt` metadata chunks | **LEAK** | **clean** | **clean** | **LEAK** | **LEAK** |
| 10. Multimodal Base64 JPEG `APP1` EXIF GPS & `COM` markers | **LEAK** | **clean** | **clean** | **LEAK** | **LEAK** |
| **Total Surfaces Leaked** | **`10 / 10`** | **`0 / 10`** | **`0 / 10`** | **`6 / 10`** | **`6 / 10`** |
| **Median Wire Round-Trip (`p50`)** | `0.32 ms` | **`2.26 ms`** | **`6.50 ms`** | `7.92 ms` | `3.46 ms` |

---

## 5. Threats to Validity, Reproducibility & References

### 5.1 Threats to Validity & Limitations
1. **Training-Generator Overlap (`†`):** Systems utilizing `crp4222/privaite-pii-minilm` (`PrivAiTe minilm`, `PrivAiTe ultrafast`, `Local LLM Proxy Strict`) share exposure to the training splits of five corpora (`Nemotron`, `OpenPII`, `Gretel EN`, `Gretel Finance`, `MAPA`, with all evaluated test documents deduplicated prior to training). Generalization claims should be weighted toward **`TAB`**, **`Privy`**, and **`acme_support_big`**.
2. **Construct Validity of Formal Docket Citations:** On `TAB`, `137` of `378` direct spans (`36.2%`) are court application numbers (`CODE`, e.g., `no. 12345/06`). **Table 4 (`A3b`)** explicitly isolates neural Bayes decoding without docket grammar (`90.9%` vs. `90.4%`), ensuring the probabilistic improvement and the formal-grammar improvement are reported independently.
3. **Egress Pseudonymization Boundary:** In-flight pseudonymization prevents raw identifiers from reaching cloud model logs or training pipelines, but does not prevent re-identification from unmasked narrative context ("the founder who sold Company X in May") nor restrict local filesystem reads by the coding agent itself.

### 5.2 End-to-End Reproduction

```bash
UV_HTTP_TIMEOUT=180 sh envs/build.sh harness llm_shield langchain datafog litellm presidio privaite_minilm llmguard models
.venvs/harness/bin/python -m pytest tests
.venvs/harness/bin/python -m pbench.sources tab mapa openpii nemotron gretel_en gretel_fin privy
.venvs/harness/bin/python -m pbench.structured
.venvs/harness/bin/python -m pbench.run
.venvs/harness/bin/python -m pbench.agent_egress
.venvs/harness/bin/python -m pbench.acme_repo_eval
.venvs/harness/bin/python -m pbench.report
.venvs/harness/bin/python -m pbench.plots
```

### 5.3 References

1. **Pilán, I., Lison, P., Øvrelid, L., Papadopoulou, A., Sánchez, D., & Batet, M. (2022).** *The Text Anonymization Benchmark (TAB): A Dedicated Corpus and Evaluation Framework for Text Anonymization.* Computational Linguistics, 48(4), 1053–1101. https://doi.org/10.1162/coli_a_00458 (`ACL Anthology: 2022.cl-4.19`)
2. **Gianola, L., Ajausks, Ē., Arranz, V., Bendahman, C., Bié, L., et al. (2020).** *Automatic Removal of Identifying Information in Official EU Languages for Public Administrations: The MAPA Project.* Legal Knowledge and Information Systems (JURIX 2020), Frontiers in Artificial Intelligence and Applications, Vol. 334, pp. 223–226, IOS Press. https://doi.org/10.3233/FAIA200869
3. **Arranz, V., Choukri, K., Cuadros, M., García-Pablos, A., Gianola, L., Grouin, C., Herranz, M., Paroubek, P., & Zweigenbaum, P. (2022).** *MAPA Project: Ready-to-Go Open-Source Datasets and Deep Learning Technology to Remove Identifying Information from Text Documents.* Proceedings of the Legal and Ethical Issues Workshop @ LREC 2022, pp. 64–72, European Language Resources Association (ELRA). https://doi.org/10.63317/3o8okt9m7r2n (`ACL Anthology: 2022.legal-1.12`).
4. **Wang, W., Wei, F., Dong, L., Bao, H., Yang, N., & Zhou, M. (2020).** *MiniLM: Deep Self-Attention Distillation for Task-Agnostic Compression of Pre-Trained Transformers.* Advances in Neural Information Processing Systems (NeurIPS), 33, 5776–5788.
5. **Zaratiana, U., Tomeh, N., Holat, P., & Charnois, T. (2024).** *GLiNER: Generalist Model for Named Entity Recognition using Bidirectional Transformer.* Proceedings of the 2024 Conference of the North American Chapter of the Association for Computational Linguistics: Human Language Technologies (NAACL-HLT 2024, Vol. 1: Long Papers), pp. 5364–5376 (`ACL Anthology: 2024.naacl-long.300`).
6. **Mendels, O., Peled, C., Vaisman Levy, N., Hart, S., Rosenthal, T., & Lahiani, L. (2018).** *Microsoft Presidio: Context-Aware, Pluggable and Customizable PII Anonymization Service for Text and Images.* Microsoft Open Source. https://microsoft.github.io/presidio
7. **Steier, A., Manoel, A., Haushalter, A., & Van Segbroeck, M. (2025).** *Nemotron-PII: Synthesized Data for Privacy-Preserving AI.* NVIDIA Corporation (`CC BY 4.0`). https://huggingface.co/datasets/nvidia/Nemotron-PII
8. **Van Rijsbergen, C. J. (1979).** *Information Retrieval* (2nd ed.). Butterworth-Heinemann (formal $E / F_\beta$ effectiveness measure).
9. **Efron, B., & Tibshirani, R. J. (1993).** *An Introduction to the Bootstrap.* Chapman & Hall/CRC Monographs on Statistics and Applied Probability.
10. **crp4222 (2026).** *PrivAiTe & privaite-bench: Reproducible Evaluation of PII Redaction for LLM Traffic.* MIT / BSD-3-Clause. https://github.com/crp4222/privaite-bench

### License
Code & figures: [MIT License](LICENSE). Full upstream attributions & dataset licenses: [CREDITS.md](CREDITS.md).
