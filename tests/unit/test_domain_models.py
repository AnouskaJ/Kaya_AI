import pytest
from pydantic import ValidationError

from relaygate.domain.models import (
    ClaimType,
    EvidenceClaim,
    EvidenceClaimDraft,
    LocalExtractionResponse,
    SourceSpan,
    new_id,
)


def test_id_generation():
    doc_id = new_id("doc")
    assert doc_id.startswith("doc_")
    assert len(doc_id) == 16


def test_source_span_immutability():
    span = SourceSpan(
        id="span1",
        document_id="doc1",
        document_name="spec.txt",
        locator="line 10",
        text="The vendor shall test.",
    )
    with pytest.raises(ValidationError):
        span.text = "Changed"


def test_local_extraction_response_schema():
    draft = EvidenceClaimDraft(
        obligation_key="controls.mapping",
        claim_type=ClaimType.OWNER,
        value="Vendor owns controls",
        source_span_id="span1",
        quote="Vendor owns controls",
        confidence=0.95,
    )
    resp = LocalExtractionResponse(claims=[draft])
    assert len(resp.claims) == 1
    assert resp.claims[0].claim_type == ClaimType.OWNER

    # Test max_length constraint (max 6)
    with pytest.raises(ValidationError):
        LocalExtractionResponse(claims=[draft] * 7)


def test_confidence_bounds():
    with pytest.raises(ValidationError):
        EvidenceClaim(
            obligation_key="key",
            claim_type=ClaimType.REQUIREMENT,
            value="v",
            source_span_id="s1",
            quote="q",
            confidence=1.5,
            extractor="test",
        )
