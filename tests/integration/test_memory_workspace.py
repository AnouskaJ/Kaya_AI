"""Integration tests: memory lifecycle and telemetry in a real SQLite workspace."""
from __future__ import annotations

import pytest

from relaygate.application.memory_service import InsightsService, MemoryService
from relaygate.domain.memory import MemoryStatus
from relaygate.infrastructure.workspace import ProjectWorkspace


@pytest.fixture()
def ws(tmp_path):
    w = ProjectWorkspace(tmp_path / "integ")
    w.initialize("Integration Project")
    return w


class TestMemoryLifecycle:
    def test_full_lifecycle_pending_to_approved(self, ws):
        svc = MemoryService(ws)
        card = svc.propose_memory(title="Important learning", content="Always verify dry storage.")
        assert ws.get_memory_card(card.id) is not None
        svc.review_memory(card.id, "approve")
        reloaded = ws.get_memory_card(card.id)
        assert reloaded.status == MemoryStatus.APPROVED

    def test_rejected_card_not_in_active_query(self, ws):
        svc = MemoryService(ws)
        card = svc.propose_memory(title="Bad note", content="Wrong info.")
        svc.review_memory(card.id, "reject")
        active = svc.query_active_memories()
        assert not any(c.id == card.id for c in active)

    def test_multiple_cards_list_all(self, ws):
        svc = MemoryService(ws)
        for i in range(5):
            svc.propose_memory(title=f"Note {i}", content=f"Content {i}")
        all_cards = svc.list_memories()
        assert len(all_cards) == 5


class TestTelemetry:
    def test_telemetry_recorded_on_propose(self, ws):
        svc = MemoryService(ws)
        svc.propose_memory(title="T", content="C")
        events = ws.list_telemetry()
        assert any(e.event_type == "memory_proposed" for e in events)

    def test_telemetry_recorded_on_approve(self, ws):
        svc = MemoryService(ws)
        card = svc.propose_memory(title="T", content="C")
        svc.review_memory(card.id, "approve")
        events = ws.list_telemetry()
        types = {e.event_type for e in events}
        assert "memory_proposed" in types
        assert "memory_approved" in types

    def test_insights_summary_counts_memory(self, ws):
        mem_svc = MemoryService(ws)
        card = mem_svc.propose_memory(title="T", content="C")
        mem_svc.review_memory(card.id, "approve")
        mem_svc.propose_memory(title="T2", content="C2")  # stays pending

        summary = InsightsService(ws).get_summary()
        assert summary.total_memories == 2
        assert summary.approved_memories == 1
        assert summary.pending_memories == 1

    def test_vendor_risk_scorecard_baseline(self, ws):
        scorecard = InsightsService(ws).get_vendor_risk_scorecard("SomeVendor")
        assert scorecard.vendor_name == "SomeVendor"
        assert scorecard.total_evaluations == 0
        assert scorecard.risk_score is None
        assert "Insufficient evidence" in scorecard.risk_basis
