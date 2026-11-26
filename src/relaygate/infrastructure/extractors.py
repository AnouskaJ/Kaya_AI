from __future__ import annotations

import re
from collections.abc import Iterable

from relaygate.domain.models import ClaimType, EvidenceClaim, Obligation, SourceSpan

MARKER_PATTERN = re.compile(
    r"^\s*(REQ(?:UIREMENT)?|OWNER|EXCLUDE|VERIFY)\s*:\s*"
    r"(?P<key>[a-z0-9_]+)\s*(?:=|-)\s*(?P<value>.+?)\s*$",
    re.IGNORECASE,
)
REQUIREMENT_SIGNAL = re.compile(r"\b(shall|must|required|requires?)\b", re.IGNORECASE)


class DeterministicExtractor:
    """Small, inspectable baseline for explicit requirement evidence.

    It is deliberately not an LLM substitute. It recognizes only tagged
    records and explicit requirement wording. Ownership, exclusions, and
    verification in ordinary documents stay with the local model.
    """

    extractor_name = "deterministic/v1"

    def extract(
        self, spans: Iterable[SourceSpan], obligations: Iterable[Obligation]
    ) -> list[EvidenceClaim]:
        obligation_list = list(obligations)
        known_keys = {obligation.key for obligation in obligation_list}
        claims: list[EvidenceClaim] = []
        for span in spans:
            match = MARKER_PATTERN.match(span.text)
            if match:
                key = match.group("key").lower()
                if key not in known_keys:
                    continue
                marker = match.group(1).upper()
                claim_type = {
                    "REQ": ClaimType.REQUIREMENT,
                    "REQUIREMENT": ClaimType.REQUIREMENT,
                    "OWNER": ClaimType.OWNER,
                    "EXCLUDE": ClaimType.SCOPE_EXCLUSION,
                    "VERIFY": ClaimType.VERIFICATION,
                }[marker]
                claims.append(
                    EvidenceClaim(
                        obligation_key=key,
                        claim_type=claim_type,
                        value=match.group("value").strip(),
                        source_span_id=span.id,
                        quote=span.text,
                        confidence=0.98,
                        extractor=self.extractor_name,
                    )
                )
                continue
            if not REQUIREMENT_SIGNAL.search(span.text):
                continue
            lowered = span.text.casefold()
            for obligation in obligation_list:
                if not any(keyword.casefold() in lowered for keyword in obligation.keywords):
                    continue
                claims.append(
                    EvidenceClaim(
                        obligation_key=obligation.key,
                        claim_type=ClaimType.REQUIREMENT,
                        value=span.text.strip(),
                        source_span_id=span.id,
                        quote=span.text,
                        confidence=0.90,
                        extractor="deterministic/explicit-requirement-v1",
                    )
                )
        return claims


def relevant_spans(
    spans: Iterable[SourceSpan], obligations: Iterable[Obligation]
) -> list[SourceSpan]:
    """Routes only potentially relevant local text to the model."""
    obligation_list = list(obligations)
    keys = {obligation.key.lower() for obligation in obligation_list}
    keywords = {
        keyword.lower() for obligation in obligation_list for keyword in obligation.keywords
    }
    selected: list[SourceSpan] = []
    for span in spans:
        match = MARKER_PATTERN.match(span.text)
        if match:
            if match.group("key").lower() in keys:
                selected.append(span)
            continue
        text = span.text.lower()
        if any(keyword in text for keyword in keywords):
            selected.append(span)
    return selected
