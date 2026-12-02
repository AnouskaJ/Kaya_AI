import pytest

from relaygate.domain.models import (
    ClaimType,
    EvidenceClaim,
    FindingStatus,
    GateDecision,
    InterfaceKind,
    Obligation,
)
from relaygate.domain.rules import GatePolicy


@pytest.fixture
def sample_obligation() -> Obligation:
    return Obligation(
        key="test_pkg",
        interface_kind=InterfaceKind.ELECTRICAL,
        title="Electrical test interface",
        required_outcome="Testing outcome",
        criticality="high",
        requires_owner=True,
        requires_verification=True,
        keywords=["test", "electrical"],
    )


def make_claim(
    obligation_key: str, claim_type: ClaimType, confidence: float = 0.95
) -> EvidenceClaim:
    return EvidenceClaim(
        obligation_key=obligation_key,
        claim_type=claim_type,
        value="Test Value",
        source_span_id="doc1:line:1",
        quote="Test quote",
        confidence=confidence,
        extractor="test_extractor",
    )


def test_no_requirement_yields_unknown(sample_obligation: Obligation):
    policy = GatePolicy(confidence_threshold=0.7)
    finding = policy.evaluate(sample_obligation, [], 1)
    assert finding.status == FindingStatus.UNKNOWN
    assert "No source-backed requirement" in finding.rationale


def test_low_confidence_yields_unknown(sample_obligation: Obligation):
    policy = GatePolicy(confidence_threshold=0.7)
    claims = [
        make_claim(sample_obligation.key, ClaimType.REQUIREMENT, confidence=0.5),
        make_claim(sample_obligation.key, ClaimType.OWNER, confidence=0.9),
    ]
    finding = policy.evaluate(sample_obligation, claims, 1)
    assert finding.status == FindingStatus.UNKNOWN
    assert "below the confidence threshold" in finding.rationale


def test_conflict_between_owner_and_exclusion(sample_obligation: Obligation):
    policy = GatePolicy(confidence_threshold=0.7)
    claims = [
        make_claim(sample_obligation.key, ClaimType.REQUIREMENT),
        make_claim(sample_obligation.key, ClaimType.OWNER),
        make_claim(sample_obligation.key, ClaimType.SCOPE_EXCLUSION),
    ]
    finding = policy.evaluate(sample_obligation, claims, 1)
    assert finding.status == FindingStatus.CONFLICTING
    assert "scope exclusion" in finding.rationale


def test_missing_owner_yields_unowned(sample_obligation: Obligation):
    policy = GatePolicy(confidence_threshold=0.7)
    claims = [
        make_claim(sample_obligation.key, ClaimType.REQUIREMENT),
        make_claim(sample_obligation.key, ClaimType.VERIFICATION),
    ]
    finding = policy.evaluate(sample_obligation, claims, 1)
    assert finding.status == FindingStatus.UNOWNED
    assert "no source-backed accountable party" in finding.rationale


def test_missing_verification_yields_unverified(sample_obligation: Obligation):
    policy = GatePolicy(confidence_threshold=0.7)
    claims = [
        make_claim(sample_obligation.key, ClaimType.REQUIREMENT),
        make_claim(sample_obligation.key, ClaimType.OWNER),
    ]
    finding = policy.evaluate(sample_obligation, claims, 1)
    assert finding.status == FindingStatus.UNVERIFIED
    assert "no source-backed test" in finding.rationale


def test_fully_evidenced_yields_covered(sample_obligation: Obligation):
    policy = GatePolicy(confidence_threshold=0.7)
    claims = [
        make_claim(sample_obligation.key, ClaimType.REQUIREMENT),
        make_claim(sample_obligation.key, ClaimType.OWNER),
        make_claim(sample_obligation.key, ClaimType.VERIFICATION),
    ]
    finding = policy.evaluate(sample_obligation, claims, 1)
    assert finding.status == FindingStatus.COVERED


def test_decision_hold_on_high_criticality_unowned_or_conflict(sample_obligation: Obligation):
    policy = GatePolicy()
    f1 = policy.evaluate(
        sample_obligation, [make_claim(sample_obligation.key, ClaimType.REQUIREMENT)], 1
    )
    assert f1.status == FindingStatus.UNOWNED
    assert policy.decision([f1]) == GateDecision.HOLD


def test_decision_review_required_on_unverified_or_medium():
    med_ob = Obligation(
        key="med_ob",
        interface_kind=InterfaceKind.COMMERCIAL,
        title="Commercial",
        required_outcome="Outcome",
        criticality="medium",
        keywords=["comm"],
    )
    policy = GatePolicy()
    f = policy.evaluate(med_ob, [make_claim(med_ob.key, ClaimType.REQUIREMENT)], 1)
    assert f.status == FindingStatus.UNOWNED
    assert policy.decision([f]) == GateDecision.REVIEW_REQUIRED


def test_decision_ready_when_all_covered(sample_obligation: Obligation):
    policy = GatePolicy()
    claims = [
        make_claim(sample_obligation.key, ClaimType.REQUIREMENT),
        make_claim(sample_obligation.key, ClaimType.OWNER),
        make_claim(sample_obligation.key, ClaimType.VERIFICATION),
    ]
    f = policy.evaluate(sample_obligation, claims, 1)
    assert f.status == FindingStatus.COVERED
    assert policy.decision([f]) == GateDecision.READY
