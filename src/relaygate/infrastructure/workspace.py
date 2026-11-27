from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from relaygate.domain.memory import (
    MemoryCard,
    MemoryScope,
    MemoryStatus,
    StandardOperatingProcedure,
    TelemetryEvent,
)
from relaygate.domain.models import (
    DocumentKind,
    Package,
    ProjectDocument,
    ProjectState,
    SourceSpan,
    utc_now,
)

STATE_DIR = ".relaygate"
DATABASE_FILE = "relaygate.sqlite3"
LEGACY_STATE_FILE = "state.json"
RUNS_DIR = "runs"
DOCUMENTS_DIR = "documents"


class WorkspaceError(RuntimeError):
    pass


class ProjectWorkspace:
    """Local project persistence with SQLite as the audit system of record.

    Source files remain in the project directory for human inspection. Project
    metadata and immutable analysis reports live in SQLite. A one-time,
    read-only migration preserves JSON workspaces created by the early
    prototype.
    """

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    @property
    def state_dir(self) -> Path:
        return self.root / STATE_DIR

    @property
    def database_path(self) -> Path:
        return self.state_dir / DATABASE_FILE

    @property
    def legacy_state_path(self) -> Path:
        return self.state_dir / LEGACY_STATE_FILE

    @property
    def documents_dir(self) -> Path:
        return self.state_dir / DOCUMENTS_DIR

    @property
    def runs_dir(self) -> Path:
        """Legacy run directory retained only for automatic migration."""
        return self.state_dir / RUNS_DIR

    def exists(self) -> bool:
        return self.database_path.exists() or self.legacy_state_path.exists()

    def initialize(self, name: str) -> ProjectState:
        if self.exists() or self.state_dir.exists():
            raise WorkspaceError(f"RelayGate project already exists at {self.root}")
        self.state_dir.mkdir(parents=True, exist_ok=False)
        self.documents_dir.mkdir()
        state = ProjectState(schema_version=3, name=name)
        with self._transaction(create=True) as connection:
            self._create_schema(connection)
            self._write_meta(connection, state)
        return state

    def load_state(self) -> ProjectState:
        self._ensure_database()
        with self._connection() as connection:
            meta = {
                row["key"]: row["value"]
                for row in connection.execute("SELECT key, value FROM project_meta")
            }
            if not meta:
                raise WorkspaceError(f"RelayGate project metadata is missing at {self.root}")
            packages = [
                dict(row)
                for row in connection.execute(
                    "SELECT id, name, equipment_type, external_ref FROM packages "
                    "ORDER BY external_ref"
                )
            ]
            documents = [
                dict(row)
                for row in connection.execute(
                    "SELECT id, kind, original_name, stored_path, content_sha256, imported_at "
                    "FROM documents ORDER BY imported_at, id"
                )
            ]
        return ProjectState(
            schema_version=int(meta.get("schema_version", "3")),
            name=meta["name"],
            created_at=meta["created_at"],
            packages=packages,
            documents=documents,
        )

    def save_state(self, state: ProjectState) -> None:
        self._ensure_database()
        with self._transaction() as connection:
            self._write_meta(connection, state)
            connection.executemany(
                """
                INSERT INTO packages (id, name, equipment_type, external_ref)
                VALUES (:id, :name, :equipment_type, :external_ref)
                ON CONFLICT(id) DO UPDATE SET
                  name=excluded.name,
                  equipment_type=excluded.equipment_type,
                  external_ref=excluded.external_ref
                """,
                [package.model_dump(mode="json") for package in state.packages],
            )
            connection.executemany(
                """
                INSERT INTO documents (id, kind, original_name, stored_path, content_sha256, imported_at)
                VALUES (:id, :kind, :original_name, :stored_path, :content_sha256, :imported_at)
                ON CONFLICT(id) DO UPDATE SET
                  kind=excluded.kind,
                  original_name=excluded.original_name,
                  stored_path=excluded.stored_path,
                  content_sha256=excluded.content_sha256,
                  imported_at=excluded.imported_at
                """,
                [document.model_dump(mode="json") for document in state.documents],
            )

    def add_package(self, name: str, equipment_type: str, external_ref: str) -> Package:
        state = self.load_state()
        if any(package.external_ref == external_ref for package in state.packages):
            raise WorkspaceError(f"A package with reference {external_ref!r} already exists.")
        package = Package(name=name, equipment_type=equipment_type, external_ref=external_ref)
        state.packages.append(package)
        self.save_state(state)
        return package

    def find_package(self, reference: str) -> Package:
        state = self.load_state()
        matches = [
            package
            for package in state.packages
            if package.external_ref == reference or package.name.casefold() == reference.casefold()
        ]
        if not matches:
            raise WorkspaceError(f"No package matched {reference!r}.")
        if len(matches) > 1:
            raise WorkspaceError(f"Package reference {reference!r} is ambiguous.")
        return matches[0]

    def add_document(self, source: Path, kind: DocumentKind) -> ProjectDocument:
        if not source.is_file():
            raise WorkspaceError(f"Document does not exist: {source}")
        state = self.load_state()
        content = source.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        destination_name = f"{digest[:12]}_{source.name}"
        destination = self.documents_dir / destination_name
        if not destination.exists():
            shutil.copy2(source, destination)
        document = ProjectDocument(
            kind=kind,
            original_name=source.name,
            stored_path=str(destination.relative_to(self.root)),
            content_sha256=digest,
        )
        state.documents.append(document)
        self.save_state(state)
        return document

    def add_text_document(self, name: str, content: str, kind: DocumentKind) -> ProjectDocument:
        source = self.root / name
        source.write_text(content, encoding="utf-8")
        return self.add_document(source, kind)

    def write_run(self, run_id: str, payload: dict[str, Any]) -> None:
        self._ensure_database()
        package_id = str(payload.get("package", {}).get("id", ""))
        if not package_id:
            raise WorkspaceError("Analysis payload has no package ID.")
        created_at = str(payload.get("completed_at") or utc_now().isoformat())
        with self._transaction() as connection:
            connection.execute(
                """
                INSERT INTO analysis_runs (id, package_id, created_at, payload_json)
                VALUES (?, ?, ?, ?)
                """,
                (
                    run_id,
                    package_id,
                    created_at,
                    json.dumps(payload, separators=(",", ":"), default=str),
                ),
            )
            findings = payload.get("findings", [])
            connection.executemany(
                """
                INSERT INTO findings (
                  analysis_run_id, finding_id, obligation_key, status, confidence, rationale, evidence_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        run_id,
                        finding["id"],
                        finding["obligation"]["key"],
                        finding["status"],
                        finding["confidence"],
                        finding["rationale"],
                        len(finding.get("evidence", [])),
                    )
                    for finding in findings
                ],
            )
            claim_rows = [
                (
                    run_id,
                    finding["id"],
                    claim["id"],
                    claim["obligation_key"],
                    claim["claim_type"],
                    claim["value"],
                    claim["source_span_id"],
                    claim["quote"],
                    claim["confidence"],
                    claim["extractor"],
                )
                for finding in findings
                for claim in finding.get("evidence", [])
            ]
            connection.executemany(
                """
                INSERT INTO evidence_claims (
                  analysis_run_id, finding_id, claim_id, obligation_key, claim_type,
                  value, source_span_id, quote, confidence, extractor
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                claim_rows,
            )

    def persist_source_spans(self, spans: list[SourceSpan]) -> None:
        """Persist normalized source text before evidence claims reference it."""
        self._ensure_database()
        with self._transaction() as connection:
            connection.executemany(
                """
                INSERT INTO source_spans (id, document_id, locator, text)
                VALUES (:id, :document_id, :locator, :text)
                ON CONFLICT(id) DO UPDATE SET
                  document_id=excluded.document_id,
                  locator=excluded.locator,
                  text=excluded.text
                """,
                [
                    span.model_dump(include={"id", "document_id", "locator", "text"})
                    for span in spans
                ],
            )

    def analysis_run_payloads(self) -> Iterator[dict[str, Any]]:
        self._ensure_database()
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT payload_json FROM analysis_runs ORDER BY created_at DESC, id DESC"
            ).fetchall()
        for row in rows:
            yield json.loads(row["payload_json"])

    def _ensure_database(self) -> None:
        if self.database_path.exists():
            with self._transaction(create=True) as connection:
                self._create_schema(connection)
            return
        if self.legacy_state_path.exists():
            self._migrate_legacy_json()
            return
        raise WorkspaceError(
            f"No RelayGate project found at {self.root}. Run `relaygate init` or `relaygate demo init`."
        )

    def _migrate_legacy_json(self) -> None:
        legacy_state = ProjectState.model_validate_json(
            self.legacy_state_path.read_text(encoding="utf-8")
        )
        with self._transaction(create=True) as connection:
            self._create_schema(connection)
        self.save_state(legacy_state.model_copy(update={"schema_version": 3}))
        for path in self.runs_dir.glob("analysis_*.json"):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                self.write_run(path.stem, payload)
            except (json.JSONDecodeError, WorkspaceError):
                # A malformed historical run remains on disk for review; it must
                # not prevent the usable project state from being migrated.
                continue

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def _transaction(self, *, create: bool = False) -> Iterator[sqlite3.Connection]:
        if not create:
            self._ensure_database()
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _create_schema(connection: sqlite3.Connection) -> None:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS project_meta (
              key TEXT PRIMARY KEY,
              value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS packages (
              id TEXT PRIMARY KEY,
              name TEXT NOT NULL,
              equipment_type TEXT NOT NULL,
              external_ref TEXT NOT NULL UNIQUE
            );
            CREATE TABLE IF NOT EXISTS documents (
              id TEXT PRIMARY KEY,
              kind TEXT NOT NULL,
              original_name TEXT NOT NULL,
              stored_path TEXT NOT NULL,
              content_sha256 TEXT NOT NULL,
              imported_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS source_spans (
              id TEXT PRIMARY KEY,
              document_id TEXT NOT NULL REFERENCES documents(id),
              locator TEXT NOT NULL,
              text TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS analysis_runs (
              id TEXT PRIMARY KEY,
              package_id TEXT NOT NULL REFERENCES packages(id),
              created_at TEXT NOT NULL,
              payload_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS findings (
              analysis_run_id TEXT NOT NULL REFERENCES analysis_runs(id),
              finding_id TEXT NOT NULL,
              obligation_key TEXT NOT NULL,
              status TEXT NOT NULL,
              confidence REAL NOT NULL,
              rationale TEXT NOT NULL,
              evidence_count INTEGER NOT NULL,
              PRIMARY KEY (analysis_run_id, finding_id)
            );
            CREATE TABLE IF NOT EXISTS evidence_claims (
              analysis_run_id TEXT NOT NULL,
              finding_id TEXT NOT NULL,
              claim_id TEXT NOT NULL,
              obligation_key TEXT NOT NULL,
              claim_type TEXT NOT NULL,
              value TEXT NOT NULL,
              source_span_id TEXT NOT NULL REFERENCES source_spans(id),
              quote TEXT NOT NULL,
              confidence REAL NOT NULL,
              extractor TEXT NOT NULL,
              PRIMARY KEY (analysis_run_id, claim_id),
              FOREIGN KEY (analysis_run_id, finding_id)
                REFERENCES findings(analysis_run_id, finding_id)
            );
            CREATE INDEX IF NOT EXISTS idx_analysis_runs_package_created
              ON analysis_runs(package_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_source_spans_document ON source_spans(document_id);
            CREATE INDEX IF NOT EXISTS idx_evidence_claims_finding
              ON evidence_claims(analysis_run_id, finding_id);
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
            );
            CREATE TABLE IF NOT EXISTS sops (
              id TEXT PRIMARY KEY,
              code TEXT NOT NULL UNIQUE,
              title TEXT NOT NULL,
              equipment_type TEXT NOT NULL,
              version TEXT NOT NULL,
              checkpoints_json TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS telemetry_events (
              id TEXT PRIMARY KEY,
              project_id TEXT NOT NULL,
              package_id TEXT,
              event_type TEXT NOT NULL,
              payload_json TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_memory_status_scope 
              ON memory_cards(status, scope, scope_target);
            CREATE INDEX IF NOT EXISTS idx_telemetry_event_type 
              ON telemetry_events(event_type, created_at DESC);
            """
        )

    def add_memory_card(self, card: MemoryCard) -> MemoryCard:
        self._ensure_database()
        with self._transaction() as connection:
            connection.execute(
                """
                INSERT INTO memory_cards (
                    id, project_id, scope, scope_target, category, title, content,
                    source_attribution, status, confidence, created_at, reviewed_at, reviewed_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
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
                ),
            )
        return card

    def update_memory_card(self, card: MemoryCard) -> None:
        self._ensure_database()
        with self._transaction() as connection:
            connection.execute(
                """
                UPDATE memory_cards SET
                    scope = ?,
                    scope_target = ?,
                    category = ?,
                    title = ?,
                    content = ?,
                    source_attribution = ?,
                    status = ?,
                    confidence = ?,
                    reviewed_at = ?,
                    reviewed_by = ?
                WHERE id = ?
                """,
                (
                    card.scope.value,
                    card.scope_target,
                    card.category.value,
                    card.title,
                    card.content,
                    card.source_attribution,
                    card.status.value,
                    card.confidence,
                    card.reviewed_at.isoformat() if card.reviewed_at else None,
                    card.reviewed_by,
                    card.id,
                ),
            )

    def get_memory_card(self, memory_id: str) -> MemoryCard | None:
        self._ensure_database()
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM memory_cards WHERE id = ?", (memory_id,)
            ).fetchone()
            if not row:
                return None
            return MemoryCard.model_validate(dict(row))

    def list_memory_cards(
        self,
        status: MemoryStatus | None = None,
        scope: MemoryScope | None = None,
        scope_target: str | None = None,
    ) -> list[MemoryCard]:
        self._ensure_database()
        query = "SELECT * FROM memory_cards WHERE 1=1"
        params: list[Any] = []
        if status:
            query += " AND status = ?"
            params.append(status.value)
        if scope:
            query += " AND scope = ?"
            params.append(scope.value)
        if scope_target:
            query += " AND (scope_target = ? OR scope_target = '*')"
            params.append(scope_target)
        query += " ORDER BY created_at DESC"
        with self._connection() as connection:
            rows = connection.execute(query, params).fetchall()
            return [MemoryCard.model_validate(dict(row)) for row in rows]

    def add_sop(self, sop: StandardOperatingProcedure) -> StandardOperatingProcedure:
        self._ensure_database()
        with self._transaction() as connection:
            connection.execute(
                """
                INSERT INTO sops (id, code, title, equipment_type, version, checkpoints_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(code) DO UPDATE SET
                    title = excluded.title,
                    equipment_type = excluded.equipment_type,
                    version = excluded.version,
                    checkpoints_json = excluded.checkpoints_json
                """,
                (
                    sop.id,
                    sop.code,
                    sop.title,
                    sop.equipment_type,
                    sop.version,
                    json.dumps([chk.model_dump(mode="json") for chk in sop.checkpoints]),
                    sop.created_at.isoformat(),
                ),
            )
        return sop

    def list_sops(self, equipment_type: str | None = None) -> list[StandardOperatingProcedure]:
        self._ensure_database()
        query = "SELECT * FROM sops"
        params: list[Any] = []
        if equipment_type:
            query += " WHERE equipment_type = ?"
            params.append(equipment_type)
        query += " ORDER BY code ASC"
        with self._connection() as connection:
            rows = connection.execute(query, params).fetchall()
            sops: list[StandardOperatingProcedure] = []
            for row in rows:
                chk_data = json.loads(row["checkpoints_json"])
                sop = StandardOperatingProcedure(
                    id=row["id"],
                    code=row["code"],
                    title=row["title"],
                    equipment_type=row["equipment_type"],
                    version=row["version"],
                    checkpoints=chk_data,
                    created_at=row["created_at"],
                )
                sops.append(sop)
            return sops

    def get_sop_by_code(self, code: str) -> StandardOperatingProcedure | None:
        self._ensure_database()
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM sops WHERE code = ?", (code,)).fetchone()
            if not row:
                return None
            chk_data = json.loads(row["checkpoints_json"])
            return StandardOperatingProcedure(
                id=row["id"],
                code=row["code"],
                title=row["title"],
                equipment_type=row["equipment_type"],
                version=row["version"],
                checkpoints=chk_data,
                created_at=row["created_at"],
            )

    def record_telemetry(self, event: TelemetryEvent) -> None:
        self._ensure_database()
        with self._transaction() as connection:
            connection.execute(
                """
                INSERT INTO telemetry_events (id, project_id, package_id, event_type, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    event.id,
                    event.project_id,
                    event.package_id,
                    event.event_type,
                    json.dumps(event.payload, separators=(",", ":"), default=str),
                    event.created_at.isoformat(),
                ),
            )

    def list_telemetry(self, event_type: str | None = None) -> list[TelemetryEvent]:
        self._ensure_database()
        query = "SELECT * FROM telemetry_events"
        params: list[Any] = []
        if event_type:
            query += " WHERE event_type = ?"
            params.append(event_type)
        query += " ORDER BY created_at DESC"
        with self._connection() as connection:
            rows = connection.execute(query, params).fetchall()
            return [
                TelemetryEvent(
                    id=row["id"],
                    project_id=row["project_id"],
                    package_id=row["package_id"],
                    event_type=row["event_type"],
                    payload=json.loads(row["payload_json"]),
                    created_at=row["created_at"],
                )
                for row in rows
            ]

    @staticmethod
    def _write_meta(connection: sqlite3.Connection, state: ProjectState) -> None:
        values = {
            "schema_version": "3",
            "name": state.name,
            "created_at": state.created_at.isoformat(),
        }
        connection.executemany(
            """
            INSERT INTO project_meta (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value
            """,
            values.items(),
        )


def workspace_from_cwd() -> ProjectWorkspace:
    return ProjectWorkspace(Path.cwd())
