from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field

from relaygate.domain.models import InterfaceKind, new_id, utc_now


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


class MemoryCard(BaseModel):
    id: str = Field(default_factory=lambda: new_id("mem"))
    project_id: str
    scope: MemoryScope = MemoryScope.PROJECT
    scope_target: str = "*"  # package external_ref, vendor name, or "*"
    category: MemoryCategory = MemoryCategory.SCOPE_CLARIFICATION
    title: str
    content: str
    source_attribution: str  # e.g., "User conversation", "RFI-014 resolution"
    status: MemoryStatus = MemoryStatus.PENDING_REVIEW
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    created_at: datetime = Field(default_factory=utc_now)
    reviewed_at: datetime | None = None
    reviewed_by: str | None = None


class SOPCheckpoint(BaseModel):
    id: str = Field(default_factory=lambda: new_id("chk"))
    interface_kind: InterfaceKind
    obligation_key: str
    requirement_summary: str
    mandatory_criteria: list[str]
    criticality: Literal["high", "medium", "low"] = "high"


class StandardOperatingProcedure(BaseModel):
    id: str = Field(default_factory=lambda: new_id("sop"))
    code: str  # e.g., "SOP-MV-01"
    title: str
    equipment_type: str = "mv_switchgear"
    version: str = "1.0"
    checkpoints: list[SOPCheckpoint] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class SOPCriterionFinding(BaseModel):
    criterion: str
    status: Literal["satisfied", "not_evidenced"]
    evidence_quote: str | None = None
    rationale: str


class SOPComplianceFinding(BaseModel):
    checkpoint: SOPCheckpoint
    status: Literal["compliant", "non_compliant", "review_required"]
    rationale: str
    evidence_quotes: list[str] = Field(default_factory=list)
    criteria: list[SOPCriterionFinding] = Field(default_factory=list)


class SOPComplianceReport(BaseModel):
    sop_code: str
    sop_title: str
    package_ref: str
    overall_status: Literal["compliant", "non_compliant", "review_required"]
    findings: list[SOPComplianceFinding]
    evaluated_at: datetime = Field(default_factory=utc_now)


class TelemetryEvent(BaseModel):
    id: str = Field(default_factory=lambda: new_id("evt"))
    project_id: str
    package_id: str | None = None
    event_type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class VendorRiskScorecard(BaseModel):
    vendor_name: str
    total_evaluations: int
    observed_findings: int = 0
    unowned_count: int
    conflict_count: int
    risk_score: float | None = None  # withheld until there is a minimally useful sample
    risk_basis: str
    top_excluded_interfaces: list[str]


class TelemetrySummary(BaseModel):
    total_runs: int
    hold_count: int
    ready_count: int
    review_required_count: int
    total_memories: int
    approved_memories: int
    pending_memories: int
    frequent_unowned_interfaces: list[tuple[str, int]]
