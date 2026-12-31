# Credits & Provenance

`llm-privacy-bench` builds upon open-source benchmark infrastructure, public academic corpora, and open weights. We gratefully acknowledge:

1. **Baseline Corpus Protocol, Scorer & 25 Baseline System Evaluations:**
   - Derived from [`crp4222/privaite-bench`](https://github.com/crp4222/privaite-bench) (`MIT License`, Copyright © 2026 `crp4222`), including the pinned Hugging Face dataset revisions (`pbench/sources.py`), label-agnostic character/span bootstrap scorer (`pbench/score.py`), 6-carrier OpenAI request builder (`pbench/structured.py`), seeded `acme_support` repository generator (`agent_workflow/`), and the 25 baseline offset records in `results/runs/`.
2. **Multilingual Token-Classification Backbone Weights:**
   - [`crp4222/privaite-pii-minilm`](https://huggingface.co/crp4222/privaite-pii-minilm) (`BSD-3-Clause`), fine-tuned on [`microsoft/Multilingual-MiniLM-L12-H384`](https://huggingface.co/microsoft/Multilingual-MiniLM-L12-H384) (`MIT`).
3. **Public Evaluation Corpora (Downloaded Directly From Upstream Publishers, Never Redistributed):**
   - **TAB (Text Anonymization Benchmark):** Pilán et al. (2022), *Computational Linguistics* 48(4), 1053–1101 (`MIT`).
   - **MAPA EUR-Lex:** Gianola et al. (2020, JURIX) & Arranz et al. (2022, LREC LEGAL Workshop), 7-language EU legal documents (`CC BY 4.0`).
   - **PIILO:** Burleigh et al., human-annotated student essays (`CC BY 4.0`).
   - **Privy:** Beki, structured API/JSON payloads (`MIT`).
   - **NVIDIA Nemotron-PII:** Steier et al. (2025), NVIDIA (`CC BY 4.0`).
   - **Ai4Privacy OpenPII 1M:** Ai4Privacy (`CC BY 4.0`).
   - **Gretel PII Masking EN v1 & Multilingual Finance:** Gretel.ai (`Apache-2.0`).
