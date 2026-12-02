from relaygate.domain.models import (
    ClaimType,
    EvidenceClaim,
    InterfaceKind,
    Obligation,
    SourceSpan,
)
from relaygate.infrastructure.ollama import validate_citations


def sample_span() -> SourceSpan:
    return SourceSpan(
        id="span_01",
        document_id="doc_01",
        document_name="spec.txt",
        locator="line 5",
        text="Electrical contractor shall install and test the grounding system.",
    )


def sample_obligation() -> Obligation:
    return Obligation(
        key="grounding",
        interface_kind=InterfaceKind.ELECTRICAL,
        title="Grounding",
        required_outcome="Grounding installation and continuity",
        criticality="high",
        keywords=["grounding", "ground", "bonding"],
    )


def test_validate_citations_exact_match():
    span = sample_span()
    obligation = sample_obligation()
    claim = EvidenceClaim(
        obligation_key=obligation.key,
        claim_type=ClaimType.OWNER,
        value="Electrical contractor",
        source_span_id=span.id,
        quote="Electrical contractor shall install and test the grounding system.",
        confidence=0.92,
        extractor="ollama/test",
    )
    result = validate_citations([claim], [span], [obligation])
    assert len(result.accepted) == 1
    assert result.rejected_count == 0


def test_validate_citations_rejects_hallucinated_quote():
    span = sample_span()
    obligation = sample_obligation()
    claim = EvidenceClaim(
        obligation_key=obligation.key,
        claim_type=ClaimType.OWNER,
        value="General contractor",
        source_span_id=span.id,
        quote="General contractor shall install all grounding pads.",
        confidence=0.95,
        extractor="ollama/test",
    )
    result = validate_citations([claim], [span], [obligation])
    assert len(result.accepted) == 0
    assert result.rejected_count == 1


def test_validate_citations_rejects_missing_keyword():
    span = SourceSpan(
        id="span_02",
        document_id="doc_01",
        document_name="spec.txt",
        locator="line 8",
        text="Subcontractor shall arrive at the job site on Monday morning.",
    )
    obligation = sample_obligation()
    claim = EvidenceClaim(
        obligation_key=obligation.key,
        claim_type=ClaimType.OWNER,
        value="Subcontractor",
        source_span_id=span.id,
        quote="Subcontractor shall arrive at the job site",
        confidence=0.95,
        extractor="ollama/test",
    )
    result = validate_citations([claim], [span], [obligation])
    assert len(result.accepted) == 0
    assert result.rejected_count == 1


def test_validate_citations_rejects_invalid_signal():
    span = sample_span()
    obligation = sample_obligation()
    # Tagging positive owner statement as scope_exclusion
    claim = EvidenceClaim(
        obligation_key=obligation.key,
        claim_type=ClaimType.SCOPE_EXCLUSION,
        value="Grounding excluded",
        source_span_id=span.id,
        quote="install and test the grounding system",
        confidence=0.95,
        extractor="ollama/test",
    )
    result = validate_citations([claim], [span], [obligation])
    assert len(result.accepted) == 0
    assert result.rejected_count == 1


def test_validate_citations_rejects_low_confidence():
    span = sample_span()
    obligation = sample_obligation()
    claim = EvidenceClaim(
        obligation_key=obligation.key,
        claim_type=ClaimType.OWNER,
        value="Electrical contractor",
        source_span_id=span.id,
        quote="Electrical contractor shall install and test the grounding system.",
        confidence=0.55,  # below 0.70 threshold
        extractor="ollama/test",
    )
    result = validate_citations([claim], [span], [obligation])
    assert len(result.accepted) == 0
    assert result.rejected_count == 1
