from __future__ import annotations

from collections import Counter

from relaygate.domain.memory import (
    MemoryCard,
    MemoryCategory,
    MemoryScope,
    MemoryStatus,
    SOPCheckpoint,
    SOPComplianceFinding,
    SOPComplianceReport,
    SOPCriterionFinding,
    StandardOperatingProcedure,
    TelemetryEvent,
    TelemetrySummary,
    VendorRiskScorecard,
)
from relaygate.domain.models import AnalysisReport, InterfaceKind, utc_now
from relaygate.infrastructure.cloud_db import (
    CloudDatabaseError,
    sync_memory_card_to_cloud,
    sync_telemetry_to_cloud,
)
from relaygate.infrastructure.workspace import ProjectWorkspace, WorkspaceError

DEFAULT_SOPS: list[StandardOperatingProcedure] = [
    StandardOperatingProcedure(
        code="SOP-MV-01",
        title="MV Switchgear Site Demarcation & Testing Standard",
        equipment_type="mv_switchgear",
        version="1.0",
        checkpoints=[
            SOPCheckpoint(
                interface_kind=InterfaceKind.LOGISTICS,
                obligation_key="delivery_custody",
                requirement_summary="Signed custody transfer and verified dry-storage environment prior to offload.",
                mandatory_criteria=["delivery acceptance signed", "dry storage verified"],
                criticality="high",
            ),
            SOPCheckpoint(
                interface_kind=InterfaceKind.PHYSICAL,
                obligation_key="foundation_anchorage",
                requirement_summary="Pad readiness, seismic anchorage, and minimum 48-inch working clearances verified.",
                mandatory_criteria=["equipment pad complete", "anchorage verified", "working clearances met"],
                criticality="high",
            ),
            SOPCheckpoint(
                interface_kind=InterfaceKind.ELECTRICAL,
                obligation_key="grounding",
                requirement_summary="Grounding and bonding continuity verified before energization.",
                mandatory_criteria=["bonding continuity verified", "ground test documented"],
                criticality="high",
            ),
            SOPCheckpoint(
                interface_kind=InterfaceKind.CONTROLS,
                obligation_key="controls_point_mapping",
                requirement_summary="BMS/DCIM point mapping approved by Owner at least 30 days prior to FAT.",
                mandatory_criteria=["point mapping authored", "gateway integration assigned"],
                criticality="high",
            ),
            SOPCheckpoint(
                interface_kind=InterfaceKind.COMMISSIONING,
                obligation_key="fat_acceptance",
                requirement_summary="Factory acceptance test witnessed with written disposition of manufacturing exceptions.",
                mandatory_criteria=["witness record retained", "exceptions closed"],
                criticality="high",
            ),
        ],
    )
]


class MemoryService:
    def __init__(self, workspace: ProjectWorkspace) -> None:
        self.workspace = workspace

    def propose_memory(
        self,
        title: str,
        content: str,
        *,
        scope: MemoryScope = MemoryScope.PROJECT,
        scope_target: str = "*",
        category: MemoryCategory = MemoryCategory.SCOPE_CLARIFICATION,
        source_attribution: str = "User conversation",
        confidence: float = 1.0,
    ) -> MemoryCard:
        state = self.workspace.load_state()
        card = MemoryCard(
            project_id=state.name,
            scope=scope,
            scope_target=scope_target,
            category=category,
            title=title,
            content=content,
            source_attribution=source_attribution,
            status=MemoryStatus.PENDING_REVIEW,
            confidence=confidence,
        )
        self.workspace.add_memory_card(card)
        event = TelemetryEvent(
            project_id=state.name,
            event_type="memory_proposed",
            payload={"memory_id": card.id, "title": card.title, "scope": card.scope.value},
        )
        self.workspace.record_telemetry(event)
        try:
            sync_memory_card_to_cloud(card)
            sync_telemetry_to_cloud(event)
        except CloudDatabaseError:
            pass
        return card

    def review_memory(
        self,
        memory_id: str,
        decision: str,  # approve | reject
        reviewer: str = "Project Lead",
    ) -> MemoryCard:
        card = self.workspace.get_memory_card(memory_id)
        if not card:
            raise WorkspaceError(f"No memory card with ID {memory_id!r} exists.")
        if card.status != MemoryStatus.PENDING_REVIEW:
            raise WorkspaceError(
                f"Memory {memory_id!r} has already been reviewed ({card.status.value}); "
                "only pending cards can be approved or rejected."
            )
        if decision.lower() in {"approve", "approved"}:
            card.status = MemoryStatus.APPROVED
        elif decision.lower() in {"reject", "rejected"}:
            card.status = MemoryStatus.REJECTED
        else:
            raise WorkspaceError("Review decision must be 'approve' or 'reject'.")

        card.reviewed_at = utc_now()
        card.reviewed_by = reviewer
        self.workspace.update_memory_card(card)

        state = self.workspace.load_state()
        event = TelemetryEvent(
            project_id=state.name,
            event_type=f"memory_{card.status.value}",
            payload={"memory_id": card.id, "reviewer": reviewer},
        )
        self.workspace.record_telemetry(event)
        try:
            sync_memory_card_to_cloud(card)
            sync_telemetry_to_cloud(event)
        except CloudDatabaseError:
            pass
        return card

    def list_memories(
        self,
        status: MemoryStatus | None = None,
        scope: MemoryScope | None = None,
    ) -> list[MemoryCard]:
        return self.workspace.list_memory_cards(status=status, scope=scope)

    def query_active_memories(
        self,
        package_ref: str | None = None,
        vendor_name: str | None = None,
    ) -> list[MemoryCard]:
        """Fetch all approved memory cards that apply to this package or vendor."""
        approved = self.workspace.list_memory_cards(status=MemoryStatus.APPROVED)
        matched: list[MemoryCard] = []
        for card in approved:
            if card.scope == MemoryScope.GLOBAL or card.scope_target == "*":
                matched.append(card)
            elif card.scope == MemoryScope.PACKAGE and package_ref and card.scope_target == package_ref:
                matched.append(card)
            elif (
                card.scope == MemoryScope.VENDOR
                and vendor_name
                and card.scope_target.casefold() == vendor_name.casefold()
            ):
                matched.append(card)
            elif card.scope == MemoryScope.PROJECT:
                matched.append(card)
        return matched


class SOPService:
    def __init__(self, workspace: ProjectWorkspace) -> None:
        self.workspace = workspace
        self._ensure_default_sops()

    def _ensure_default_sops(self) -> None:
        for sop in DEFAULT_SOPS:
            existing = self.workspace.get_sop_by_code(sop.code)
            if not existing:
                self.workspace.add_sop(sop)

    def list_sops(self, equipment_type: str | None = None) -> list[StandardOperatingProcedure]:
        return self.workspace.list_sops(equipment_type=equipment_type)

    def get_sop(self, code: str) -> StandardOperatingProcedure:
        sop = self.workspace.get_sop_by_code(code)
        if not sop:
            raise WorkspaceError(f"No SOP with code {code!r} found.")
        return sop

    def evaluate_compliance(
        self,
        package_ref: str,
        sop_code: str = "SOP-MV-01",
        analysis_report: AnalysisReport | None = None,
    ) -> SOPComplianceReport:
        sop = self.get_sop(sop_code)
        package = self.workspace.find_package(package_ref)

        if not analysis_report:
            # Load latest run from workspace
            for payload in self.workspace.analysis_run_payloads():
                rep = AnalysisReport.model_validate(payload)
                if rep.package.id == package.id:
                    analysis_report = rep
                    break

        if not analysis_report:
            raise WorkspaceError(
                f"Package {package_ref!r} must be analyzed before SOP compliance can be verified."
            )

        finding_map = {f.obligation.key: f for f in analysis_report.findings}
        findings: list[SOPComplianceFinding] = []
        has_non_compliant = False
        has_review = False

        for chk in sop.checkpoints:
            f = finding_map.get(chk.obligation_key)
            evidence_quotes = [claim.quote for claim in f.evidence] if f else []
            criteria_results: list[SOPCriterionFinding] = []
            for criterion in chk.mandatory_criteria:
                normalized = " ".join(criterion.casefold().split())
                matched_quote = next(
                    (quote for quote in evidence_quotes
                     if normalized in " ".join(quote.casefold().split())),
                    None,
                )
                criteria_results.append(
                    SOPCriterionFinding(
                        criterion=criterion,
                        status="satisfied" if matched_quote else "not_evidenced",
                        evidence_quote=matched_quote,
                        rationale=(
                            "The mandatory criterion appears explicitly in retained source evidence."
                            if matched_quote
                            else "No retained evidence explicitly demonstrates this criterion; human verification is required."
                        ),
                    )
                )

            all_criteria_satisfied = bool(criteria_results) and all(
                item.status == "satisfied" for item in criteria_results
            )
            if not f:
                findings.append(
                    SOPComplianceFinding(
                        checkpoint=chk,
                        status="review_required",
                        rationale="No analysis finding exists for this checkpoint; the criterion cannot be verified.",
                        criteria=criteria_results,
                    )
                )
                has_review = True
            elif f.status.value in {"unowned", "conflicting"}:
                findings.append(
                    SOPComplianceFinding(
                        checkpoint=chk,
                        status="non_compliant",
                        rationale=f"Interface has unresolved contractual failure: {f.status.value.upper()} ({f.rationale})",
                        evidence_quotes=evidence_quotes,
                        criteria=criteria_results,
                    )
                )
                has_non_compliant = True
            elif f.status.value in {"unverified", "unknown"} or not all_criteria_satisfied:
                missing = [item.criterion for item in criteria_results if item.status != "satisfied"]
                detail = "; missing explicit evidence for: " + ", ".join(missing) if missing else ""
                findings.append(
                    SOPComplianceFinding(
                        checkpoint=chk,
                        status="review_required",
                        rationale=f"Checkpoint evidence is incomplete or not independently demonstrated{detail}.",
                        evidence_quotes=evidence_quotes,
                        criteria=criteria_results,
                    )
                )
                has_review = True
            else:
                findings.append(
                    SOPComplianceFinding(
                        checkpoint=chk,
                        status="compliant",
                        rationale="The interface is covered and every mandatory SOP criterion has explicit matching evidence.",
                        evidence_quotes=evidence_quotes,
                        criteria=criteria_results,
                    )
                )

        if has_non_compliant:
            overall = "non_compliant"
        elif has_review:
            overall = "review_required"
        else:
            overall = "compliant"

        report = SOPComplianceReport(
            sop_code=sop.code,
            sop_title=sop.title,
            package_ref=package.external_ref,
            overall_status=overall,
            findings=findings,
        )

        state = self.workspace.load_state()
        self.workspace.record_telemetry(
            TelemetryEvent(
                project_id=state.name,
                package_id=package.id,
                event_type="sop_evaluated",
                payload={"sop_code": sop.code, "overall_status": overall},
            )
        )
        return report


class InsightsService:
    def __init__(self, workspace: ProjectWorkspace) -> None:
        self.workspace = workspace

    def record_run(self, report: AnalysisReport) -> None:
        state = self.workspace.load_state()
        self.workspace.record_telemetry(
            TelemetryEvent(
                project_id=state.name,
                package_id=report.package.id,
                event_type="analysis_completed",
                payload={
                    "run_id": report.id,
                    "package_ref": report.package.external_ref,
                    "decision": report.decision.value,
                    "findings_count": len(report.findings),
                    "unowned_count": sum(1 for f in report.findings if f.status.value == "unowned"),
                    "conflicting_count": sum(1 for f in report.findings if f.status.value == "conflicting"),
                },
            )
        )

    def get_summary(self) -> TelemetrySummary:
        runs = list(self.workspace.analysis_run_payloads())
        total_runs = len(runs)
        hold_count = 0
        ready_count = 0
        review_required_count = 0
        unowned_obligations: Counter[str] = Counter()

        for run in runs:
            decision = run.get("decision")
            if decision == "hold":
                hold_count += 1
            elif decision == "ready":
                ready_count += 1
            elif decision == "review_required":
                review_required_count += 1

            for f in run.get("findings", []):
                if f.get("status") in {"unowned", "conflicting"}:
                    key = f.get("obligation", {}).get("key")
                    if key:
                        unowned_obligations[key] += 1

        memories = self.workspace.list_memory_cards()
        approved_mems = sum(1 for m in memories if m.status == MemoryStatus.APPROVED)
        pending_mems = sum(1 for m in memories if m.status == MemoryStatus.PENDING_REVIEW)

        return TelemetrySummary(
            total_runs=total_runs,
            hold_count=hold_count,
            ready_count=ready_count,
            review_required_count=review_required_count,
            total_memories=len(memories),
            approved_memories=approved_mems,
            pending_memories=pending_mems,
            frequent_unowned_interfaces=unowned_obligations.most_common(5),
        )

    def get_vendor_risk_scorecard(self, vendor_name: str) -> VendorRiskScorecard:
        """Analyze runs and memory cards for patterns related to a specific contractor/vendor."""
        runs = list(self.workspace.analysis_run_payloads())
        vendor_runs = [
            run for run in runs
            if any(
                vendor_name.casefold() in str(claim.get("value", "")).casefold()
                or vendor_name.casefold() in str(claim.get("quote", "")).casefold()
                for finding in run.get("findings", [])
                for claim in finding.get("evidence", [])
            )
        ]
        eval_count = len(vendor_runs)
        vendor_findings = [
            finding
            for run in vendor_runs
            for finding in run.get("findings", [])
            if any(
                vendor_name.casefold() in str(claim.get("value", "")).casefold()
                or vendor_name.casefold() in str(claim.get("quote", "")).casefold()
                for claim in finding.get("evidence", [])
            )
        ]
        unowned_count = sum(1 for finding in vendor_findings if finding.get("status") == "unowned")
        conflict_count = sum(1 for finding in vendor_findings if finding.get("status") == "conflicting")
        excluded_keys: Counter[str] = Counter()
        for finding in vendor_findings:
            for claim in finding.get("evidence", []):
                if (
                    claim.get("claim_type") == "scope_exclusion"
                    and (
                        vendor_name.casefold() in str(claim.get("value", "")).casefold()
                        or vendor_name.casefold() in str(claim.get("quote", "")).casefold()
                    )
                ):
                    excluded_keys[claim.get("obligation_key")] += 1

        # Do not manufacture a risk rating from a tiny or empty sample.
        if eval_count < 3 or not vendor_findings:
            risk_score = None
            risk_basis = (
                f"Insufficient evidence: {eval_count} vendor-specific evaluation(s), "
                f"{len(vendor_findings)} attributable finding(s); at least 3 evaluations are required."
            )
        else:
            risk_score = min(1.0, (unowned_count + 2 * conflict_count) / len(vendor_findings))
            risk_basis = (
                "Observed issue rate: (unowned findings + 2 × conflicting findings) / "
                "vendor-attributable findings. This is an operational indicator, not a validated prediction."
            )

        return VendorRiskScorecard(
            vendor_name=vendor_name,
            total_evaluations=eval_count,
            observed_findings=len(vendor_findings),
            unowned_count=unowned_count,
            conflict_count=conflict_count,
            risk_score=round(risk_score, 2) if risk_score is not None else None,
            risk_basis=risk_basis,
            top_excluded_interfaces=[k for k, _ in excluded_keys.most_common(3)],
        )
