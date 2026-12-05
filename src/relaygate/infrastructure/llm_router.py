"""Smart model & capacity router for RelayGate.

Supports:
1. Explicit selection via `--model` and `--provider` (`ollama`, `gemini`, `groq`, `auto`).
2. Cost-effective `auto` mode:
   - Skips LLM completely when deterministic markers already cover the spans.
   - Measures span/token complexity and selects the lightest adequate model
     from installed local Ollama models (e.g., 1b/3b/4b for simple spans,
     larger local model for dense/complex spans).
   - Falls back to free-tier cloud LLMs (`groq` / `gemini`) if configured and
     local Ollama is unavailable.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Protocol

from relaygate.domain.memory import MemoryCard
from relaygate.domain.models import EvidenceClaim, Obligation, SourceSpan
from relaygate.infrastructure.cloud_llm import CloudLLMExtractor
from relaygate.infrastructure.ollama import OllamaHealth, OllamaStructuredExtractor


class StructuredExtractorProtocol(Protocol):
    model: str

    def health(self) -> OllamaHealth: ...

    def extract(
        self,
        spans: list[SourceSpan],
        obligations: list[Obligation],
        *,
        memory_context: list[MemoryCard] | None = None,
    ) -> list[EvidenceClaim]: ...


@dataclass(frozen=True)
class ModelSelection:
    extractor: StructuredExtractorProtocol | None
    provider: str  # "deterministic" | "ollama" | "gemini" | "groq"
    model_name: str | None
    reason: str


_PARAM_SIZE_RE = re.compile(r"(\d+(?:\.\d+)?)b\b", re.IGNORECASE)


def _estimate_param_billions(model_name: str) -> float:
    match = _PARAM_SIZE_RE.search(model_name)
    return float(match.group(1)) if match else 7.0


def _pick_local_model_for_complexity(
    installed: tuple[str, ...],
    preferred: str,
    complexity: str,
) -> str:
    if not installed:
        return preferred
    # Sort installed models by parameter size ascending (lightweight/cheap first).
    ranked = sorted(installed, key=_estimate_param_billions)
    if complexity == "low":
        # Prefer preferred model if it's lightweight (<= 4B), else pick smallest installed
        if preferred in installed and _estimate_param_billions(preferred) <= 4.5:
            return preferred
        return ranked[0]
    # High complexity: prefer preferred if >= 4B, else pick largest installed
    if preferred in installed and _estimate_param_billions(preferred) >= 4.0:
        return preferred
    return ranked[-1]


class SmartModelRouter:
    """Chooses the right local or cloud extraction capacity for the task."""

    def __init__(
        self,
        *,
        ollama_extractor: OllamaStructuredExtractor | None = None,
    ) -> None:
        self.ollama_extractor = ollama_extractor or OllamaStructuredExtractor()

    @staticmethod
    def assess_complexity(spans: list[SourceSpan], deterministic_claims: list[EvidenceClaim]) -> str:
        """Estimate extraction complexity without making an LLM call."""
        # Count spans that do NOT contain explicit tagged [KEY:...] markers
        untagged = [s for s in spans if "[" not in s.text or ":" not in s.text]
        total_chars = sum(len(s.text) for s in untagged)
        if not untagged and deterministic_claims:
            return "none"
        if len(untagged) <= 12 and total_chars <= 3000:
            return "low"
        return "high"

    def select(
        self,
        *,
        llm_mode: str,
        provider: str = "auto",
        model: str | None = None,
        spans: list[SourceSpan] | None = None,
        deterministic_claims: list[EvidenceClaim] | None = None,
    ) -> ModelSelection:
        if llm_mode == "off" or provider == "deterministic":
            return ModelSelection(
                extractor=None,
                provider="deterministic",
                model_name=None,
                reason="Deterministic-only mode selected.",
            )

        # Parse prefix syntax like "gemini:gemini-3.5-flash-lite" or "groq:llama-3.1-8b-instant"
        resolved_provider = provider.lower().strip()
        resolved_model = model
        if resolved_model and ":" in resolved_model and resolved_provider == "auto":
            prefix, rest = resolved_model.split(":", 1)
            if prefix in {"gemini", "groq", "ollama"}:
                resolved_provider = prefix
                resolved_model = rest

        # Explicit cloud provider requested
        if resolved_provider in {"gemini", "groq"}:
            cloud = CloudLLMExtractor(provider=resolved_provider, model=resolved_model)
            return ModelSelection(
                extractor=cloud,
                provider=resolved_provider,
                model_name=cloud.model,
                reason=f"Explicit cloud provider {resolved_provider}:{cloud.model} selected.",
            )

        # Explicit local Ollama model requested
        if resolved_provider == "ollama" or (resolved_model and resolved_provider == "auto"):
            chosen_model = resolved_model or self.ollama_extractor.model
            extractor = (
                self.ollama_extractor
                if chosen_model == self.ollama_extractor.model
                else OllamaStructuredExtractor(
                    base_url=self.ollama_extractor.base_url,
                    model=chosen_model,
                    timeout_seconds=self.ollama_extractor.timeout_seconds,
                )
            )
            return ModelSelection(
                extractor=extractor,
                provider="ollama",
                model_name=chosen_model,
                reason=f"Explicit local model {chosen_model} selected.",
            )

        # Auto capacity routing
        complexity = self.assess_complexity(spans or [], deterministic_claims or [])
        if llm_mode == "auto" and complexity == "none":
            return ModelSelection(
                extractor=None,
                provider="deterministic",
                model_name=None,
                reason="Auto router: deterministic markers cover all spans (LLM skipped to save cost/latency).",
            )

        health = self.ollama_extractor.health()
        if health.reachable and health.models:
            chosen = _pick_local_model_for_complexity(
                health.models, self.ollama_extractor.model, complexity
            )
            extractor = (
                self.ollama_extractor
                if chosen == self.ollama_extractor.model
                else OllamaStructuredExtractor(
                    base_url=self.ollama_extractor.base_url,
                    model=chosen,
                    timeout_seconds=self.ollama_extractor.timeout_seconds,
                )
            )
            return ModelSelection(
                extractor=extractor,
                provider="ollama",
                model_name=chosen,
                reason=f"Auto router selected local {chosen} for {complexity}-complexity spans.",
            )

        # Fallback to cloud free-tier if API key is configured
        if os.getenv("GROQ_API_KEY"):
            cloud = CloudLLMExtractor(provider="groq")
            return ModelSelection(
                extractor=cloud,
                provider="groq",
                model_name=cloud.model,
                reason=f"Auto router fell back to Groq ({cloud.model}) — local Ollama unavailable.",
            )
        if os.getenv("GEMINI_API_KEY"):
            cloud = CloudLLMExtractor(provider="gemini")
            return ModelSelection(
                extractor=cloud,
                provider="gemini",
                model_name=cloud.model,
                reason=f"Auto router fell back to Gemini ({cloud.model}) — local Ollama unavailable.",
            )

        return ModelSelection(
            extractor=self.ollama_extractor,
            provider="ollama",
            model_name=self.ollama_extractor.model,
            reason=health.reason or "No local or cloud LLM available.",
        )
