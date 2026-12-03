# RelayGate Mind Memory & SOP Engine — Low-Level Design (LLD)

## 1. Domain Entities & Schemas

### 1.1 Enumerations
```python
class MemoryStatus(StrEnum):
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    ARCHIVED = "archived"

class MemoryScope(StrEnum):
    PACKAGE = "package"
    PROJECT = "project"
    VENDOR = "vendor"
    GLOBAL = "global"

class MemoryCategory(StrEnum):
    SCOPE_CLARIFICATION = "scope_clarification"
    VENDOR_BEHAVIOR = "vendor_behavior"
    TECHNICAL_PRECEDENT = "technical_precedent"
    RISK_NOTE = "risk_note"
```

### 1.2 Entities

#### `MemoryCard`
```python
class MemoryCard(BaseModel):
    id: str = Field(default_factory=lambda: new_id("mem"))
    project_id: str
    scope: MemoryScope
    scope_target: str  # package external_ref, vendor name, or "*"
    category: MemoryCategory
    title: str
    content: str
    source_attribution: str  # e.g., "User conversation", "RFI-014 resolution", "O&M Minutes"
    status: MemoryStatus = MemoryStatus.PENDING_REVIEW
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    created_at: datetime = Field(default_factory=utc_now)
    reviewed_at: datetime | None = None
    reviewed_by: str | None = None
```

#### `SOPCheckpoint` and `StandardOperatingProcedure`
```python
class SOPCheckpoint(BaseModel):
    id: str = Field(default_factory=lambda: new_id("chk"))
    interface_kind: InterfaceKind
    obligation_key: str
    requirement_summary: str
    mandatory_criteria: list[str]
    criticality: Literal["high", "medium", "low"] = "high"

class StandardOperatingProcedure(BaseModel):
    id: str = Field(default_factory=lambda: new_id("sop"))
    code: str  # e.g., "SOP-ELEC-01"
    title: str
    equipment_type: str  # "mv_switchgear"
    version: str = "1.0"
    checkpoints: list[SOPCheckpoint] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
```

#### `TelemetryEvent` and `VendorRiskMetric`
```python
class TelemetryEvent(BaseModel):
    id: str = Field(default_factory=lambda: new_id("evt"))
    project_id: str
    package_id: str | None = None
    event_type: str  # e.g. "analysis_run", "scope_gap_flagged", "memory_proposed"
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)

class VendorRiskScorecard(BaseModel):
    vendor_name: str
    total_evaluations: int
    unowned_count: int
    conflict_count: int
    risk_score: float  # 0.0 (safe) to 1.0 (high risk)
    top_excluded_interfaces: list[str]
```

---

## 2. SQLite Database Schema (Migration v4)

```sql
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
```

---

## 3. Application Services & Integration

### 3.1 `MemoryService`
- `propose_memory(scope, target, category, title, content, attribution) -> MemoryCard`: Stores in `PENDING_REVIEW`.
- `review_memory(memory_id, decision: approve|reject, reviewer: str) -> MemoryCard`: Moves candidate to `APPROVED` or `REJECTED`.
- `query_active_memories(project_id, package_ref, vendors) -> list[MemoryCard]`: Injects verified context into analysis runs.

### 3.2 `SOPService`
- `load_built_in_sops()`: Seeds initial Switchgear FAT & Demarcation SOPs.
- `evaluate_sop_compliance(package_ref, sop_code) -> SOPComplianceReport`: Checks verified evidence against SOP checkpoints.

### 3.3 `InsightsService`
- `record_event(project_id, event_type, payload)`: Appends an immutable telemetry event.
- `get_vendor_risk_scorecard(vendor_name) -> VendorRiskScorecard`: Aggregates exclusions and unowned items across all runs.
- `get_system_telemetry_summary() -> TelemetrySummary`: Computes fleet-wide gate failure distribution and resolution velocity.

---

## 4. CLI Contract

```text
# Memory Management
relaygate memory add "Apex Electrical excludes Modbus gateways" --scope vendor --target "Apex Electrical"
relaygate memory list [--status pending|approved|rejected]
relaygate memory approve <memory-id>
relaygate memory reject <memory-id>

# SOPs & Compliance
relaygate sop list
relaygate sop check --package MV-SWGR-A --sop SOP-MV-01

# Insights & Vendor Telemetry
relaygate insights [--vendor <name>]

# Local Review Portal
relaygate portal [--port 8443] [--open-browser]
```

---

## 5. Portal Architecture

The Mind Memory Review Portal is hosted via a lightweight embedded ASGI/FastAPI or Python HTTP server running locally on `http://127.0.0.1:8443`.
- **Review Queue Tab:** Cards grouped into `Pending Review (N)`, `Approved Active Context`, and `Rejected`. One-click approve/reject/edit.
- **SOPs & Checkpoints Tab:** Interactive explorer of company operating procedures and audit requirements.
- **Execution Telemetry Tab:** Live charts for Vendor Risk Index, Interface Bottleneck Distribution, and Gate Pass Rates.

---

## 6. FastMCP Tool Contracts for Amber

```python
@server.tool()
def query_mind_memory(project_path: str, topic: str, vendor: str | None = None) -> list[dict]:
    """Retrieve approved organizational memory cards relevant to a package or vendor."""

@server.tool()
def propose_memory_context(project_path: str, title: str, content: str, scope: str, target: str) -> dict:
    """Propose a new learning or contractor observation for human review."""

@server.tool()
def evaluate_sop_compliance(project_path: str, package_ref: str, sop_code: str) -> dict:
    """Verify package evidence against standard operating procedure checkpoints."""

@server.tool()
def get_vendor_risk_insights(project_path: str, vendor_name: str) -> dict:
    """Return historical risk scorecard and exclusion patterns for a supplier."""
```
