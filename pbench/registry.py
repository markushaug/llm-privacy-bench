"""Every local edge system under test: where it runs and how to describe it.

Focused exclusively on **local, on-device edge systems runnable on a MacBook**
(proxies, agent guardrails, local NLP libraries, and open-weight NER models —
zero hosted cloud APIs or Kubernetes-only enterprise appliances). Every system
in `SYSTEMS` is executed first-party from scratch on the benchmark machine.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class System:
    name: str
    title: str
    env: str
    kind: str          # "integration" | "library" | "model"
    text: bool
    payload: bool
    url: str
    note: str = ""


SYSTEMS = [
    System("llmp_strict", "Local LLM Proxy (Strict · Swift CoreML ANE)", "harness", "integration", True, True,
           "https://github.com/markushaug/local-llm-proxy",
           "native Swift CoreML ANE (BSD-3-Clause privaite-pii-minilm) + Marginalized BIO Bayes + deterministic shield"),
    System("llmp_apple", "Local LLM Proxy (macOS NaturalLanguage · 0 MB)", "harness", "integration", True, True,
           "https://github.com/markushaug/local-llm-proxy",
           "built-in macOS NLTagger + NSDataDetector + deterministic shield, zero model download"),
    System("llmp_standard", "Local LLM Proxy (Standard · Checksum/Regex)", "harness", "integration", True, True,
           "https://github.com/markushaug/local-llm-proxy",
           "zero-dependency Node.js proxy; deterministic Luhn/Mod-97/secret shield, 0 MB download"),
    System("privaite_minilm", "PrivAiTe 0.8.5 (minilm · ONNX CPU + Presidio)", "privaite_minilm", "integration", True, True,
           "https://github.com/crp4222/PrivAiTe",
           "PrivAiTe MiniLM ONNX on CPU + Presidio 7-language spaCy"),
    System("privaite_ultrafast", "PrivAiTe 0.8.5 (ultrafast · Python CoreML ANE)", "privaite_minilm", "integration", True, True,
           "https://github.com/crp4222/PrivAiTe",
           "PrivAiTe MiniLM on Apple Neural Engine via Python coremltools + Presidio blank"),
    System("privaite_light", "PrivAiTe 0.8.5 (light · Presidio + spaCy)", "privaite_minilm", "integration", True, True,
           "https://github.com/crp4222/PrivAiTe",
           "Presidio + 7-language spaCy without transformer model"),
    System("llm_shield_proxy", "LLM-Shield-Proxy (local HTTP proxy)", "llm_shield", "integration", True, True,
           "https://github.com/ninadphalak/LLM-Shield-Proxy",
           "default balanced profile (Tier 1/2 deterministic patterns; Tier 3 NER off by default)"),
    System("litellm_presidio", "LiteLLM 1.104 + Microsoft Presidio guardrail", "litellm", "integration", False, True,
           "https://docs.litellm.ai/docs/proxy/guardrails/pii_masking_v2",
           "local LiteLLM proxy calling local Presidio analyzer/anonymizer service"),
    System("litellm_content_filter", "LiteLLM 1.104 (built-in content filter)", "litellm", "integration", False, True,
           "https://docs.litellm.ai/docs/proxy/guardrails/litellm_content_filter"),
    System("datafog_pii", "DataFog 4.9 (+ LiteLLM guardrail)", "datafog", "integration", True, True,
           "https://github.com/DataFog/datafog-python"),
    System("langchain_pii", "LangChain 1.4 PIIMiddleware", "langchain", "integration", True, True,
           "https://docs.langchain.com/oss/python/langchain/middleware"),
    System("presidio", "Microsoft Presidio 2.2.364", "presidio", "library", True, False,
           "https://github.com/microsoft/presidio"),
    System("llm_guard", "ProtectAI LLM Guard 0.3.16 (Anonymize)", "llmguard", "library", True, False,
           "https://github.com/protectai/llm-guard"),
    System("privaite_pii_minilm", "PrivAiTe MiniLM (ONNX CPU model alone)", "privaite_minilm", "model", True, False,
           "https://huggingface.co/crp4222/privaite-pii-minilm"),
    System("nvidia_gliner_pii", "NVIDIA GLiNER-PII", "models", "model", True, False,
           "https://huggingface.co/nvidia/gliner-PII"),
    System("gliner_pii", "GLiNER multi-PII v1", "models", "model", True, False,
           "https://huggingface.co/urchade/gliner_multi_pii-v1"),
]
BY_NAME = {s.name: s for s in SYSTEMS}

CONTAMINATION = {
    "llm_guard": {"openpii"},
    "nvidia_gliner_pii": {"nemotron"},
    "privaite_pii_minilm": {"nemotron", "openpii", "gretel_en", "gretel_fin", "mapa"},
    "privaite_minilm": {"nemotron", "openpii", "gretel_en", "gretel_fin", "mapa"},
    "privaite_ultrafast": {"nemotron", "openpii", "gretel_en", "gretel_fin", "mapa"},
    "llmp_strict": {"nemotron", "openpii", "gretel_en", "gretel_fin", "mapa"},
}

NOT_TESTED = [
    ("AWS Comprehend, Google Cloud DLP, Azure AI Language PII, Private AI, Lakera, Skyflow",
     "cloud-hosted APIs only — outside the local on-device MacBook threat model"),
    ("Kong AI Gateway, Bifrost Enterprise, Portkey Cloud Guardrails",
     "enterprise / cloud control-plane gateways rather than standalone local MacBook developer proxies"),
    ("Piiranha v1",
     "CC-BY-NC-ND non-commercial license"),
    ("OpenAI privacy-filter (1.5B MoE, 3.1 GB) & OpenMed 3.0 (>3.5s/doc on CPU)",
     "exceed lightweight edge interactive latency / memory budgets on laptops"),
]
