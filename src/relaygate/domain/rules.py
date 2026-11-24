from __future__ import annotations

from collections import defaultdict

from relaygate.domain.models import (
    ClaimType,
    EvidenceClaim,
    Finding,
    FindingStatus,
    GateDecision,
    Obligation,
)


class GatePolicy:
    """Deterministic policy over source-validated claims."""

    def __init__(self, confidence_threshold: float = 0.70) -> None:
        self.confidence_threshold = confidence_threshold

    def evaluate(self, obligation: Obligation, claims: list[EvidenceClaim], index: int) -> Finding:
        relevant = [claim for claim in claims if claim.obligation_key == obligation.key]
        grouped: dict[ClaimType, list[EvidenceClaim]] = defaultdict(list)
        for claim in relevant:
            grouped[claim.claim_type].append(claim)

        requirements = grouped[ClaimType.REQUIREMENT]
        owners = grouped[ClaimType.OWNER]
        exclusions = grouped[ClaimType.SCOPE_EXCLUSION]
        verifications = grouped[ClaimType.VERIFICATION]
        confidence = min((claim.confidence for claim in relevant), default=0.0)

        if not requirements:
            status = FindingStatus.UNKNOWN
            rationale = "No source-backed requirement was found for this template obligation."
        elif any(claim.confidence < self.confidence_threshold for claim in relevant):
            status = FindingStatus.UNKNOWN
            rationale = (
                "Evidence exists, but one or more claims are below the confidence threshold."
            )
        elif owners and exclusions:
            status = FindingStatus.CONFLICTING
            rationale = (
                "The record contains both a source-backed owner assertion and a scope exclusion; "
                "a human must reconcile the conflict."
            )
        elif obligation.requires_owner and not owners:
            status = FindingStatus.UNOWNED
            rationale = (
                "The requirement is evidenced, but no source-backed accountable party was found."
            )
        elif obligation.requires_verification and not verifications:
            status = FindingStatus.UNVERIFIED
            rationale = (
                "An accountable party is evidenced, but no source-backed test, witness, or "
                "acceptance path was found."
            )
        else:
            status = FindingStatus.COVERED
            rationale = "Requirement, accountability, and verification evidence are present."

        return Finding(
            id=f"INT-{index:03d}",
            obligation=obligation,
            status=status,
            confidence=round(confidence, 2),
            rationale=rationale,
            evidence=relevant,
        )

    @staticmethod
    def decision(findings: list[Finding]) -> GateDecision:
        if any(
            finding.obligation.criticality == "high"
            and finding.status in {FindingStatus.UNOWNED, FindingStatus.CONFLICTING}
            for finding in findings
        ):
            return GateDecision.HOLD
        if any(finding.status != FindingStatus.COVERED for finding in findings):
            return GateDecision.REVIEW_REQUIRED
        return GateDecision.READY
