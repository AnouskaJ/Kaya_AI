from relaygate.domain.models import ClaimType, InterfaceKind, Obligation, SourceSpan
from relaygate.infrastructure.extractors import DeterministicExtractor, relevant_spans


def test_deterministic_marker_extraction():
    obligations = [
        Obligation(
            key="grounding",
            interface_kind=InterfaceKind.ELECTRICAL,
            title="Grounding",
            required_outcome="Grounding continuity",
            keywords=["grounding", "ground"],
        )
    ]
    spans = [
        SourceSpan(
            id="s1",
            document_id="d1",
            document_name="f.txt",
            locator="line 1",
            text="REQ: grounding - Package requires grounding verification",
        ),
        SourceSpan(
            id="s2",
            document_id="d1",
            document_name="f.txt",
            locator="line 2",
            text="OWNER: grounding=Electrical contractor",
        ),
        SourceSpan(
            id="s3",
            document_id="d1",
            document_name="f.txt",
            locator="line 3",
            text="EXCLUDE: grounding - Excluded from general scope",
        ),
        SourceSpan(
            id="s4",
            document_id="d1",
            document_name="f.txt",
            locator="line 4",
            text="VERIFY: grounding - Continuity test witness",
        ),
    ]
    extractor = DeterministicExtractor()
    claims = extractor.extract(spans, obligations)
    assert len(claims) == 4
    types = {c.claim_type for c in claims}
    assert types == {
        ClaimType.REQUIREMENT,
        ClaimType.OWNER,
        ClaimType.SCOPE_EXCLUSION,
        ClaimType.VERIFICATION,
    }


def test_deterministic_explicit_requirement_signal():
    obligations = [
        Obligation(
            key="grounding",
            interface_kind=InterfaceKind.ELECTRICAL,
            title="Grounding",
            required_outcome="Grounding continuity",
            keywords=["grounding", "ground"],
        )
    ]
    spans = [
        SourceSpan(
            id="s1",
            document_id="d1",
            document_name="f.txt",
            locator="line 1",
            text="The electrical lineup shall have grounding verified prior to energization.",
        ),
        SourceSpan(
            id="s2",
            document_id="d1",
            document_name="f.txt",
            locator="line 2",
            text="The switchgear is painted light gray.",
        ),
    ]
    extractor = DeterministicExtractor()
    claims = extractor.extract(spans, obligations)
    assert len(claims) == 1
    assert claims[0].claim_type == ClaimType.REQUIREMENT
    assert claims[0].obligation_key == "grounding"


def test_relevant_spans_filters_unrelated_markers():
    ob_grounding = Obligation(
        key="grounding",
        interface_kind=InterfaceKind.ELECTRICAL,
        title="Grounding",
        required_outcome="Grounding continuity",
        keywords=["grounding"],
    )
    spans = [
        SourceSpan(
            id="s1",
            document_id="d1",
            document_name="f.txt",
            locator="line 1",
            text="REQ: grounding - Must be grounded.",
        ),
        SourceSpan(
            id="s2",
            document_id="d1",
            document_name="f.txt",
            locator="line 2",
            text="REQ: controls_programming - Controls must be verified.",
        ),
    ]
    routed = relevant_spans(spans, [ob_grounding])
    assert len(routed) == 1
    assert routed[0].id == "s1"
