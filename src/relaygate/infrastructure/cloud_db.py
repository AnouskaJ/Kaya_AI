"""Cloud persistence adapters for RelayGate (Turso libSQL & Firebase Firestore).

Keeps local SQLite as the default zero-config audit store, while allowing
stateless cloud deployments (Render, Fly.io, Cloud Run) to persist and sync
Mind Memory cards, SOPs, telemetry events, and analysis reports to free-tier
cloud databases using `httpx` alone (no native DB drivers required).

Environment variables:
- Turso (SQLite-compatible libSQL over HTTP):
    TURSO_DATABASE_URL=https://<db>-<org>.turso.io   (or libsql://...)
    TURSO_AUTH_TOKEN=<jwt>
- Firebase Firestore (REST API):
    FIREBASE_PROJECT_ID=<project-id>
    FIREBASE_API_KEY=<web-api-key>  (or FIREBASE_ACCESS_TOKEN=<oauth-token>)
"""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

from relaygate.domain.memory import MemoryCard, StandardOperatingProcedure, TelemetryEvent


class CloudDatabaseError(RuntimeError):
    pass


class TursoClient:
    """Minimal Turso / libSQL HTTP pipeline client (SQLite-compatible)."""

    def __init__(
        self,
        database_url: str | None = None,
        auth_token: str | None = None,
        timeout_seconds: float = 15.0,
    ) -> None:
        raw_url = (database_url or os.getenv("TURSO_DATABASE_URL", "")).strip()
        if raw_url.startswith("libsql://"):
            raw_url = "https://" + raw_url[len("libsql://") :]
        self.database_url = raw_url.rstrip("/")
        self.auth_token = (auth_token or os.getenv("TURSO_AUTH_TOKEN", "")).strip()
        self.timeout_seconds = timeout_seconds

    @property
    def configured(self) -> bool:
        return bool(self.database_url and self.auth_token)

    def execute(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        if not self.configured:
            raise CloudDatabaseError("Turso is not configured (set TURSO_DATABASE_URL and TURSO_AUTH_TOKEN).")
        args = [_encode_turso_arg(p) for p in (params or [])]
        body = {
            "requests": [
                {"type": "execute", "stmt": {"sql": sql, "args": args}},
                {"type": "close"},
            ]
        }
        headers = {
            "Authorization": f"Bearer {self.auth_token}",
            "Content-Type": "application/json",
        }
        try:
            response = httpx.post(
                f"{self.database_url}/v2/pipeline",
                headers=headers,
                json=body,
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            data = response.json()
            result = data["results"][0]
            if result.get("type") == "error":
                raise CloudDatabaseError(result["error"].get("message", "Unknown Turso error"))
            exec_res = result["response"]["result"]
            cols = [c["name"] for c in exec_res.get("cols", [])]
            rows = []
            for raw_row in exec_res.get("rows", []):
                rows.append({col: _decode_turso_val(cell) for col, cell in zip(cols, raw_row, strict=False)})
            return rows
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as error:
            raise CloudDatabaseError(f"Turso query failed: {error}") from error

    def ensure_schema(self) -> None:
        self.execute(
            """
            CREATE TABLE IF NOT EXISTS memory_cards (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                scope TEXT NOT NULL,
                scope_target TEXT NOT NULL,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                source_attribution TEXT NOT NULL,
                status TEXT NOT NULL,
                confidence REAL NOT NULL,
                created_at TEXT NOT NULL,
                reviewed_at TEXT,
                reviewed_by TEXT
            )
            """
        )
        self.execute(
            """
            CREATE TABLE IF NOT EXISTS sops (
                id TEXT PRIMARY KEY,
                code TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                equipment_type TEXT NOT NULL,
                version TEXT NOT NULL,
                checkpoints_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        self.execute(
            """
            CREATE TABLE IF NOT EXISTS telemetry_events (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                package_id TEXT,
                event_type TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )

    def upsert_memory_card(self, card: MemoryCard) -> None:
        self.execute(
            """
            INSERT INTO memory_cards (
                id, project_id, scope, scope_target, category, title, content,
                source_attribution, status, confidence, created_at, reviewed_at, reviewed_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                status = excluded.status,
                reviewed_at = excluded.reviewed_at,
                reviewed_by = excluded.reviewed_by
            """,
            [
                card.id,
                card.project_id,
                card.scope.value,
                card.scope_target,
                card.category.value,
                card.title,
                card.content,
                card.source_attribution,
                card.status.value,
                card.confidence,
                card.created_at.isoformat(),
                card.reviewed_at.isoformat() if card.reviewed_at else None,
                card.reviewed_by,
            ],
        )

    def record_telemetry(self, event: TelemetryEvent) -> None:
        self.execute(
            """
            INSERT OR IGNORE INTO telemetry_events (
                id, project_id, package_id, event_type, payload_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                event.id,
                event.project_id,
                event.package_id,
                event.event_type,
                json.dumps(event.payload),
                event.created_at.isoformat(),
            ],
        )


class FirestoreClient:
    """Minimal Firebase Firestore REST client for free-tier cloud persistence."""

    def __init__(
        self,
        project_id: str | None = None,
        api_key: str | None = None,
        access_token: str | None = None,
        timeout_seconds: float = 15.0,
    ) -> None:
        self.project_id = (project_id or os.getenv("FIREBASE_PROJECT_ID", "")).strip()
        self.api_key = (api_key or os.getenv("FIREBASE_API_KEY", "")).strip()
        self.access_token = (access_token or os.getenv("FIREBASE_ACCESS_TOKEN", "")).strip()
        self.timeout_seconds = timeout_seconds

    @property
    def configured(self) -> bool:
        return bool(self.project_id and (self.api_key or self.access_token))

    def _base_url(self) -> str:
        return (
            f"https://firestore.googleapis.com/v1/projects/{self.project_id}"
            "/databases/(default)/documents"
        )

    def _headers_and_params(self) -> tuple[dict[str, str], dict[str, str]]:
        headers = {"Content-Type": "application/json"}
        params: dict[str, str] = {}
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        elif self.api_key:
            params["key"] = self.api_key
        return headers, params

    def upsert_document(self, collection: str, doc_id: str, data: dict[str, Any]) -> None:
        if not self.configured:
            raise CloudDatabaseError(
                "Firebase is not configured (set FIREBASE_PROJECT_ID and FIREBASE_API_KEY or FIREBASE_ACCESS_TOKEN)."
            )
        headers, params = self._headers_and_params()
        url = f"{self._base_url()}/{collection}/{doc_id}"
        fields = {k: _to_firestore_value(v) for k, v in data.items()}
        try:
            response = httpx.patch(
                url, headers=headers, params=params, json={"fields": fields}, timeout=self.timeout_seconds
            )
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise CloudDatabaseError(f"Firestore upsert failed: {error}") from error

    def upsert_memory_card(self, card: MemoryCard) -> None:
        self.upsert_document("relaygate_memories", card.id, card.model_dump(mode="json"))

    def upsert_sop(self, sop: StandardOperatingProcedure) -> None:
        self.upsert_document("relaygate_sops", sop.code, sop.model_dump(mode="json"))

    def record_telemetry(self, event: TelemetryEvent) -> None:
        self.upsert_document("relaygate_telemetry", event.id, event.model_dump(mode="json"))


def _encode_turso_arg(value: Any) -> dict[str, Any]:
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": "1" if value else "0"}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    return {"type": "text", "value": str(value)}


def _decode_turso_val(cell: dict[str, Any]) -> Any:
    t = cell.get("type")
    if t == "null":
        return None
    if t == "integer":
        return int(cell["value"])
    if t == "float":
        return float(cell["value"])
    return cell.get("value")


def _to_firestore_value(value: Any) -> dict[str, Any]:
    if value is None:
        return {"nullValue": None}
    if isinstance(value, bool):
        return {"booleanValue": value}
    if isinstance(value, int):
        return {"integerValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    if isinstance(value, list):
        return {"arrayValue": {"values": [_to_firestore_value(v) for v in value]}}
    if isinstance(value, dict):
        return {"mapValue": {"fields": {str(k): _to_firestore_value(v) for k, v in value.items()}}}
    return {"stringValue": str(value)}


def sync_memory_card_to_cloud(card: MemoryCard) -> None:
    """Best-effort cloud sync when Turso or Firebase env vars are configured."""
    turso = TursoClient()
    if turso.configured:
        turso.ensure_schema()
        turso.upsert_memory_card(card)
    firestore = FirestoreClient()
    if firestore.configured:
        firestore.upsert_memory_card(card)


def sync_telemetry_to_cloud(event: TelemetryEvent) -> None:
    """Best-effort cloud telemetry sync when Turso or Firebase env vars are configured."""
    turso = TursoClient()
    if turso.configured:
        turso.ensure_schema()
        turso.record_telemetry(event)
    firestore = FirestoreClient()
    if firestore.configured:
        firestore.record_telemetry(event)
