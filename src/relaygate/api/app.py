"""FastAPI backend wrapping RelayGate services for cloud deployment (Render / Fly.io).

Run locally::

    uvicorn relaygate.api.app:app --reload --port 8000

Environment variables:
    RELAYGATE_PROJECT_PATH   Workspace directory (defaults to ./cloud-workspace;
                             auto-seeds the demo switchgear project if empty)
    RELAYGATE_CORS_ORIGINS   Comma-separated CORS origins (default: "*")
    TURSO_DATABASE_URL       Optional Turso libSQL URL for persistent cloud DB
    TURSO_AUTH_TOKEN         Optional Turso auth token
    FIREBASE_PROJECT_ID      Optional Firebase project ID for Firestore sync
    GEMINI_API_KEY           Optional Gemini API key for cloud LLM extraction/chat
    GROQ_API_KEY             Optional Groq API key for cloud LLM extraction/chat
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from relaygate.application.chat_service import ChatService
from relaygate.application.memory_service import InsightsService, MemoryService, SOPService
from relaygate.application.services import AnalysisOptions, RelayGateService
from relaygate.domain.memory import MemoryCategory, MemoryScope
from relaygate.infrastructure.workspace import ProjectWorkspace, WorkspaceError
from relaygate.samples.demo import create_demo


class ProposeMemoryRequest(BaseModel):
    title: str
    content: str
    scope: str = "project"
    target: str = "*"
    category: str = "scope_clarification"
    attribution: str = "Web Portal"


class ReviewMemoryRequest(BaseModel):
    reviewer: str = "Project Lead"


class AnalyzeRequest(BaseModel):
    package_ref: str = "MV-SWGR-A"
    gate: str = "release"
    llm_mode: str = "auto"
    provider: str = "auto"
    model: str | None = None


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    provider: str = "auto"
    model: str | None = None


class SOPCheckRequest(BaseModel):
    package_ref: str = "MV-SWGR-A"
    sop_code: str = "SOP-MV-01"


def resolve_workspace(project_path: str | Path | None = None) -> ProjectWorkspace:
    target = Path(
        project_path or os.getenv("RELAYGATE_PROJECT_PATH", "./cloud-workspace")
    ).resolve()
    ws = ProjectWorkspace(target)
    if not ws.exists():
        ws = create_demo(target, "tagged")
        # Run an initial baseline analysis so Overview, SOPs, and Insights have live data
        RelayGateService(ws).analyze("MV-SWGR-A", AnalysisOptions(llm_mode="off"))
    return ws


def create_app(project_path: str | Path | None = None) -> FastAPI:
    app = FastAPI(
        title="RelayGate API",
        version="0.1.0",
        description="Cloud-ready OFCI interface integrity, Mind Memory, and SOP Assurance API.",
    )

    origins_raw = os.getenv("RELAYGATE_CORS_ORIGINS", "*")
    allow_origins = [o.strip() for o in origins_raw.split(",") if o.strip()] or ["*"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allow_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _ws() -> ProjectWorkspace:
        return resolve_workspace(project_path)

    @app.get("/", response_class=HTMLResponse)
    def root_ui() -> HTMLResponse:
        ui_path = Path(__file__).resolve().parents[3] / "frontend" / "index.html"
        if ui_path.exists():
            return HTMLResponse(ui_path.read_text(encoding="utf-8"))
        return HTMLResponse("<h1>RelayGate API</h1><p>Frontend not found.</p>")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "relaygate-api"}

    @app.get("/api/status")
    def status() -> dict[str, Any]:
        from relaygate.infrastructure.cloud_db import FirestoreClient, TursoClient

        ws = _ws()
        firestore = FirestoreClient()
        turso = TursoClient()
        return {
            "status": "ok",
            "workspace": str(ws.root),
            "llm": {
                "gemini_configured": bool(os.getenv("GEMINI_API_KEY")),
                "groq_configured": bool(os.getenv("GROQ_API_KEY")),
            },
            "persistence": {
                "sqlite": True,
                "firebase_configured": firestore.configured,
                "firebase_project_id": firestore.project_id or None,
                "turso_configured": turso.configured,
            },
        }

    @app.get("/api/overview")
    def overview() -> dict[str, Any]:
        ws = _ws()
        state = ws.load_state()
        runs = list(ws.analysis_run_payloads())
        latest = runs[0] if runs else None
        memories = MemoryService(ws).list_memories()
        sops = SOPService(ws).list_sops()
        summary = InsightsService(ws).get_summary()
        return {
            "project": state.name,
            "packages": [p.model_dump(mode="json") for p in state.packages],
            "latest_report": latest,
            "memories": [m.model_dump(mode="json") for m in memories],
            "sops": [s.model_dump(mode="json") for s in sops],
            "telemetry": summary.model_dump(mode="json"),
        }

    @app.get("/api/memories")
    def list_memories() -> list[dict[str, Any]]:
        cards = MemoryService(_ws()).list_memories()
        return [c.model_dump(mode="json") for c in cards]

    @app.post("/api/memories")
    def propose_memory(body: ProposeMemoryRequest) -> dict[str, Any]:
        try:
            card = MemoryService(_ws()).propose_memory(
                title=body.title,
                content=body.content,
                scope=MemoryScope(body.scope),
                scope_target=body.target,
                category=MemoryCategory(body.category),
                source_attribution=body.attribution,
            )
            return card.model_dump(mode="json")
        except (WorkspaceError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/memories/{memory_id}/approve")
    def approve_memory(memory_id: str, body: ReviewMemoryRequest | None = None) -> dict[str, Any]:
        try:
            reviewer = body.reviewer if body else "Project Lead"
            card = MemoryService(_ws()).review_memory(memory_id, "approve", reviewer)
            return {"ok": True, "card": card.model_dump(mode="json")}
        except WorkspaceError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/memories/{memory_id}/reject")
    def reject_memory(memory_id: str, body: ReviewMemoryRequest | None = None) -> dict[str, Any]:
        try:
            reviewer = body.reviewer if body else "Project Lead"
            card = MemoryService(_ws()).review_memory(memory_id, "reject", reviewer)
            return {"ok": True, "card": card.model_dump(mode="json")}
        except WorkspaceError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/sops")
    def list_sops() -> list[dict[str, Any]]:
        return [s.model_dump(mode="json") for s in SOPService(_ws()).list_sops()]

    @app.post("/api/sops/check")
    def check_sop(body: SOPCheckRequest) -> dict[str, Any]:
        try:
            report = SOPService(_ws()).evaluate_compliance(body.package_ref, body.sop_code)
            return report.model_dump(mode="json")
        except WorkspaceError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/telemetry")
    def telemetry() -> dict[str, Any]:
        return InsightsService(_ws()).get_summary().model_dump(mode="json")

    @app.get("/api/vendors/{vendor_name}/risk")
    def vendor_risk(vendor_name: str) -> dict[str, Any]:
        return InsightsService(_ws()).get_vendor_risk_scorecard(vendor_name).model_dump(mode="json")

    @app.post("/api/analyze")
    def analyze(body: AnalyzeRequest) -> dict[str, Any]:
        try:
            options = AnalysisOptions(
                gate=body.gate,
                llm_mode=body.llm_mode,
                provider=body.provider,
                model=body.model,
            )
            report = RelayGateService(_ws()).analyze(body.package_ref, options)
            return report.model_dump(mode="json")
        except (WorkspaceError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/chat")
    def chat(body: ChatRequest) -> dict[str, Any]:
        resp = ChatService(_ws(), provider=body.provider, model=body.model).handle(body.message)
        return resp.model_dump(mode="json")

    return app


app = create_app()
