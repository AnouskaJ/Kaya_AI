"""Integration tests for ChatService (natural language -> tools) and CLI options."""
from __future__ import annotations

from typer.testing import CliRunner

from relaygate.application.chat_service import ChatService
from relaygate.cli.main import app
from relaygate.domain.memory import MemoryStatus
from relaygate.samples.demo import create_demo


def test_chat_service_proposes_memory_from_natural_language(tmp_path, monkeypatch):
    ws = create_demo(tmp_path / "chat_proj", "tagged")
    # Force deterministic routing so test works offline without Ollama
    monkeypatch.setattr(ChatService, "_route_with_llm", lambda self, msg: None)

    svc = ChatService(ws)
    resp = svc.handle("can you add this context of apex dcim exclusion in mind memory")
    assert resp.tool == "propose_memory_context"
    assert "PENDING REVIEW" in resp.summary
    cards = ws.list_memory_cards()
    assert len(cards) == 1
    assert cards[0].status == MemoryStatus.PENDING_REVIEW
    assert cards[0].scope_target == "Apex Electrical"


def test_chat_service_analyzes_and_checks_sop(tmp_path, monkeypatch):
    ws = create_demo(tmp_path / "chat_sop", "tagged")
    monkeypatch.setattr(ChatService, "_route_with_llm", lambda self, msg: None)
    svc = ChatService(ws)

    ana = svc.handle("analyze package MV-SWGR-A")
    assert ana.tool == "analyze_package_interfaces"
    assert "HOLD" in ana.summary

    sop = svc.handle("check SOP compliance for MV-SWGR-A")
    assert sop.tool == "evaluate_sop_compliance"
    assert "SOP-MV-01" in sop.summary


def test_cli_analyze_accepts_provider_and_model_flags(tmp_path, monkeypatch):
    ws = create_demo(tmp_path / "cli_flags", "tagged")
    monkeypatch.chdir(ws.root)
    runner = CliRunner()
    result = runner.invoke(
        app,
        ["analyze", "--package", "MV-SWGR-A", "--provider", "deterministic", "--json"],
    )
    assert result.exit_code == 0, result.output
    assert '"decision": "hold"' in result.output


def test_cli_chat_single_ask(tmp_path, monkeypatch):
    ws = create_demo(tmp_path / "cli_chat", "tagged")
    monkeypatch.chdir(ws.root)
    monkeypatch.setattr(ChatService, "_route_with_llm", lambda self, msg: None)
    runner = CliRunner()
    result = runner.invoke(
        app,
        ["chat", "--ask", "can you add this context of apex dcim exclusion in mind memory"],
    )
    assert result.exit_code == 0, result.output
    assert "propose_memory_context" in result.output
