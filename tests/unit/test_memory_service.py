"""Unit tests for MemoryService, SOPService, and InsightsService."""
from __future__ import annotations

import pytest

from relaygate.application.memory_service import MemoryService, SOPService
from relaygate.domain.memory import MemoryScope, MemoryStatus
from relaygate.infrastructure.workspace import ProjectWorkspace


@pytest.fixture()
def workspace(tmp_path):
    ws = ProjectWorkspace(tmp_path / "proj")
    ws.initialize("Test Project")
    return ws


# ---------------------------------------------------------------------------
# MemoryService
# ---------------------------------------------------------------------------


class TestMemoryService:
    def test_propose_memory_creates_pending_card(self, workspace):
        svc = MemoryService(workspace)
        card = svc.propose_memory(
            title="Apex DCIM exclusion",
            content="Apex Electrical excludes DCIM gateways on all bids.",
            scope=MemoryScope.VENDOR,
            scope_target="Apex Electrical",
        )
        assert card.id.startswith("mem_")
        assert card.status == MemoryStatus.PENDING_REVIEW
        assert card.scope == MemoryScope.VENDOR

    def test_approve_memory_moves_to_active(self, workspace):
        svc = MemoryService(workspace)
        card = svc.propose_memory(title="T", content="C")
        approved = svc.review_memory(card.id, "approve", reviewer="Alice")
        assert approved.status == MemoryStatus.APPROVED
        assert approved.reviewed_by == "Alice"
        assert approved.reviewed_at is not None

    def test_reject_memory_moves_to_rejected(self, workspace):
        svc = MemoryService(workspace)
        card = svc.propose_memory(title="T", content="C")
        rejected = svc.review_memory(card.id, "reject")
        assert rejected.status == MemoryStatus.REJECTED

    def test_reviewed_memory_cannot_be_decided_twice(self, workspace):
        from relaygate.infrastructure.workspace import WorkspaceError

        svc = MemoryService(workspace)
        card = svc.propose_memory(title="T", content="C")
        svc.review_memory(card.id, "approve")
        with pytest.raises(WorkspaceError, match="already been reviewed"):
            svc.review_memory(card.id, "reject")

    def test_review_unknown_id_raises(self, workspace):
        from relaygate.infrastructure.workspace import WorkspaceError

        svc = MemoryService(workspace)
        with pytest.raises(WorkspaceError, match="No memory card"):
            svc.review_memory("mem_nonexistent", "approve")

    def test_query_active_memories_vendor_scope(self, workspace):
        svc = MemoryService(workspace)
        card = svc.propose_memory(
            title="V", content="C", scope=MemoryScope.VENDOR, scope_target="Apex Electrical"
        )
        svc.review_memory(card.id, "approve")
        # Should match by vendor name
        matched = svc.query_active_memories(vendor_name="Apex Electrical")
        assert any(c.id == card.id for c in matched)
        # Should NOT match for a different vendor
        not_matched = svc.query_active_memories(vendor_name="OtherCo")
        assert not any(c.id == card.id for c in not_matched)

    def test_query_active_memories_global_scope(self, workspace):
        svc = MemoryService(workspace)
        card = svc.propose_memory(
            title="G", content="C", scope=MemoryScope.GLOBAL, scope_target="*"
        )
        svc.review_memory(card.id, "approve")
        # Global cards should match regardless of filter
        matched = svc.query_active_memories(package_ref="ANYTHING")
        assert any(c.id == card.id for c in matched)

    def test_list_memories_status_filter(self, workspace):
        svc = MemoryService(workspace)
        c1 = svc.propose_memory(title="A", content="x")
        svc.propose_memory(title="B", content="y")
        svc.review_memory(c1.id, "approve")
        approved = svc.list_memories(status=MemoryStatus.APPROVED)
        pending = svc.list_memories(status=MemoryStatus.PENDING_REVIEW)
        assert len(approved) == 1 and approved[0].id == c1.id
        assert len(pending) == 1


# ---------------------------------------------------------------------------
# SOPService
# ---------------------------------------------------------------------------


class TestSOPService:
    def test_default_sops_seeded_on_init(self, workspace):
        svc = SOPService(workspace)
        sops = svc.list_sops()
        assert any(s.code == "SOP-MV-01" for s in sops)

    def test_seeding_is_idempotent(self, workspace):
        SOPService(workspace)
        SOPService(workspace)  # second init must not duplicate
        sops = SOPService(workspace).list_sops()
        assert len([s for s in sops if s.code == "SOP-MV-01"]) == 1

    def test_get_sop_returns_checkpoints(self, workspace):
        svc = SOPService(workspace)
        sop = svc.get_sop("SOP-MV-01")
        assert sop.title.startswith("MV Switchgear")
        assert len(sop.checkpoints) == 5


    def test_sop_requires_explicit_evidence_for_each_mandatory_criterion(self, workspace):
        from relaygate.domain.models import (
            AnalysisReport,
            EvidenceClaim,
            Finding,
            FindingStatus,
            GateDecision,
        )

        package = workspace.add_package("Switchgear", "mv_switchgear", "SWGR-01")
        sop_service = SOPService(workspace)
        sop = sop_service.get_sop("SOP-MV-01")
        checkpoint = sop.checkpoints[0]
        finding = Finding(
            id="finding-1",
            obligation=next(
                obligation for obligation in __import__("relaygate.domain.templates", fromlist=["template_for"]).template_for("mv_switchgear")
                if obligation.key == checkpoint.obligation_key
            ),
            status=FindingStatus.COVERED,
            confidence=0.99,
            rationale="The interface has an owner and verification path.",
            evidence=[EvidenceClaim(
                obligation_key=checkpoint.obligation_key,
                claim_type="verification",
                value="delivery acceptance signed",
                source_span_id="span-1",
                quote="Delivery acceptance signed by the receiving contractor.",
                confidence=0.99,
                extractor="test",
            )],
        )
        report = AnalysisReport(
            package=package,
            gate="standard",
            decision=GateDecision.READY,
            extraction_mode="test",
            findings=[finding],
        )
        result = sop_service.evaluate_compliance(package.external_ref, analysis_report=report)
        evaluated = next(item for item in result.findings if item.checkpoint.id == checkpoint.id)
        assert evaluated.status == "review_required"
        assert evaluated.criteria[0].status == "satisfied"
        assert evaluated.criteria[1].status == "not_evidenced"

    def test_get_unknown_sop_raises(self, workspace):
        from relaygate.infrastructure.workspace import WorkspaceError

        with pytest.raises(WorkspaceError, match="No SOP with code"):
            SOPService(workspace).get_sop("SOP-BOGUS")
