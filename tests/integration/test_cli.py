from pathlib import Path

from typer.testing import CliRunner

from relaygate.cli.main import app

runner = CliRunner()


def test_cli_init_and_doctor(tmp_path: Path):
    proj_dir = tmp_path / "my_proj"
    res = runner.invoke(app, ["init", str(proj_dir), "--name", "Project Zenith"])
    assert res.exit_code == 0
    assert "Created RelayGate project" in res.output

    # Doctor command
    doc_res = runner.invoke(app, ["doctor"])
    assert doc_res.exit_code == 0
    assert "Local LLM" in doc_res.output


def test_cli_demo_init_and_analyze_deterministic(tmp_path: Path, monkeypatch):
    demo_dir = tmp_path / "demo_test"
    res = runner.invoke(app, ["demo", "init", str(demo_dir), "--scenario", "tagged"])
    assert res.exit_code == 0
    assert "Created demo project" in res.output

    # Change current working directory to demo_test
    monkeypatch.chdir(demo_dir)

    # Run analyze with llm-mode off
    analyze_res = runner.invoke(
        app,
        ["analyze", "--package", "MV-SWGR-A", "--gate", "release", "--llm-mode", "off"],
    )
    assert analyze_res.exit_code == 0
    assert "RELAYGATE" in analyze_res.output
    assert "MV-SWGR-A" in analyze_res.output
    assert "DECISION: HOLD" in analyze_res.output

    # Run analyze with --json
    json_res = runner.invoke(
        app,
        ["analyze", "--package", "MV-SWGR-A", "--gate", "release", "--llm-mode", "off", "--json"],
    )
    assert json_res.exit_code == 0
    assert '"decision": "hold"' in json_res.output

    # Findings
    find_res = runner.invoke(app, ["findings", "--package", "MV-SWGR-A"])
    assert find_res.exit_code == 0
    assert "INT-006" in find_res.output

    # Evidence
    ev_res = runner.invoke(app, ["evidence", "--finding", "INT-006"])
    assert ev_res.exit_code == 0
    assert "EVIDENCE AUDIT :: INT-006" in ev_res.output
    assert "Controls point mapping" in ev_res.output

    # Clarify
    clarify_res = runner.invoke(
        app, ["clarify", "--finding", "INT-006", "--to", "Controls Engineer"]
    )
    assert clarify_res.exit_code == 0
    assert (
        "Subject: Clarification requested - MV-SWGR-A / Controls point mapping"
        in clarify_res.output
    )
    assert "Controls Engineer" in clarify_res.output
