from pathlib import Path

import pytest

from relaygate.domain.models import DocumentKind, SourceSpan
from relaygate.infrastructure.workspace import ProjectWorkspace, WorkspaceError


def test_workspace_init_and_state(tmp_path: Path):
    ws = ProjectWorkspace(tmp_path)
    assert not ws.exists()

    state = ws.initialize("Test Project")
    assert ws.exists()
    assert state.name == "Test Project"

    loaded = ws.load_state()
    assert loaded.name == "Test Project"


def test_cannot_reinitialize_existing(tmp_path: Path):
    ws = ProjectWorkspace(tmp_path)
    ws.initialize("First")
    with pytest.raises(WorkspaceError):
        ws.initialize("Second")


def test_add_package_and_documents(tmp_path: Path):
    ws = ProjectWorkspace(tmp_path)
    ws.initialize("Test")

    pkg = ws.add_package(name="Switchgear A", equipment_type="mv_switchgear", external_ref="SWG-A")
    assert pkg.external_ref == "SWG-A"

    found = ws.find_package("SWG-A")
    assert found.id == pkg.id

    # Duplicate package ref fails
    with pytest.raises(WorkspaceError):
        ws.add_package(name="Switchgear B", equipment_type="mv_switchgear", external_ref="SWG-A")

    # Add text document
    doc = ws.add_text_document("spec.txt", "line 1\nline 2\n", DocumentKind.SPECIFICATION)
    assert doc.original_name == "spec.txt"

    state = ws.load_state()
    assert len(state.packages) == 1
    assert len(state.documents) == 1


def test_persist_source_spans_and_runs(tmp_path: Path):
    ws = ProjectWorkspace(tmp_path)
    ws.initialize("Test")
    pkg = ws.add_package(name="Switchgear A", equipment_type="mv_switchgear", external_ref="SWG-A")
    doc = ws.add_text_document("spec.txt", "line 1\n", DocumentKind.SPECIFICATION)

    span = SourceSpan(
        id="s1",
        document_id=doc.id,
        document_name=doc.original_name,
        locator="line 1",
        text="line 1",
    )
    ws.persist_source_spans([span])

    payload = {
        "package": pkg.model_dump(mode="json"),
        "findings": [
            {
                "id": "INT-001",
                "obligation": {"key": "delivery_custody"},
                "status": "covered",
                "confidence": 0.95,
                "rationale": "OK",
                "evidence": [
                    {
                        "id": "c1",
                        "obligation_key": "delivery_custody",
                        "claim_type": "requirement",
                        "value": "Requirement text",
                        "source_span_id": "s1",
                        "quote": "line 1",
                        "confidence": 0.95,
                        "extractor": "test",
                    }
                ],
            }
        ],
    }
    ws.write_run("run_001", payload)

    runs = list(ws.analysis_run_payloads())
    assert len(runs) == 1
    assert runs[0]["findings"][0]["id"] == "INT-001"
