from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(UTC)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


class DocumentKind(StrEnum):
    SPECIFICATION = "specification"
    PURCHASE_ORDER = "purchase_order"
    CONTRACTOR_SCOPE = "contractor_scope"
    VENDOR_SUBMITTAL = "vendor_submittal"
    CONTROLS_SCOPE = "controls_scope"
    FAT_PLAN = "fat_plan"
    SCHEDULE = "schedule"
    OTHER = "other"


class InterfaceKind(StrEnum):
    PHYSICAL = "physical"
    ELECTRICAL = "electrical"
    CONTROLS = "controls"
    LOGISTICS = "logistics"
    COMMISSIONING = "commissioning"
    COMMERCIAL = "commercial"


class FindingStatus(StrEnum):
    COVERED = "covered"
    UNOWNED = "unowned"
    CONFLICTING = "conflicting"
    UNVERIFIED = "unverified"
    UNKNOWN = "unknown"


class GateDecision(StrEnum):
    READY = "ready"
    REVIEW_REQUIRED = "review_required"
    HOLD = "hold"


class ClaimType(StrEnum):
    REQUIREMENT = "requirement"
    OWNER = "owner"
    SCOPE_EXCLUSION = "scope_exclusion"
    VERIFICATION = "verification"
    ASSET_ALIAS = "asset_alias"


class SourceSpan(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    document_id: str
    document_name: str
    locator: str
    text: str


class ProjectDocument(BaseModel):
    id: str = Field(default_factory=lambda: new_id("doc"))
    kind: DocumentKind
    original_name: str
    stored_path: str
    content_sha256: str
    imported_at: datetime = Field(default_factory=utc_now)


class Package(BaseModel):
    id: str = Field(default_factory=lambda: new_id("pkg"))
    name: str
    equipment_type: str
    external_ref: str


class ProjectState(BaseModel):
    schema_version: int = 1
    name: str
    created_at: datetime = Field(default_factory=utc_now)
    documents: list[ProjectDocument] = Field(default_factory=list)
    packages: list[Package] = Field(default_factory=list)


class Obligation(BaseModel):
    key: str
    interface_kind: InterfaceKind
    title: str
    required_outcome: str
    criticality: Literal["high", "medium", "low"] = "medium"
    requires_owner: bool = True
    requires_verification: bool = True
    keywords: list[str]


class EvidenceClaim(BaseModel):
    id: str = Field(default_factory=lambda: new_id("claim"))
    obligation_key: str
    claim_type: ClaimType
    value: str
    source_span_id: str
    quote: str
    confidence: float = Field(ge=0.0, le=1.0)
    extractor: str


class Finding(BaseModel):
    id: str
    obligation: Obligation
    status: FindingStatus
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str
    evidence: list[EvidenceClaim] = Field(default_factory=list)


class AnalysisReport(BaseModel):
    id: str = Field(default_factory=lambda: new_id("analysis"))
    package: Package
    gate: str
    decision: GateDecision
    model_name: str | None = None
    extraction_mode: str
    extraction_notes: list[str] = Field(default_factory=list)
    findings: list[Finding]
    started_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime = Field(default_factory=utc_now)


class EvidenceClaimDraft(BaseModel):
    obligation_key: str
    claim_type: ClaimType
    value: str
    source_span_id: str
    quote: str
    confidence: float = Field(ge=0.0, le=1.0)


class LocalExtractionResponse(BaseModel):
    claims: list[EvidenceClaimDraft] = Field(default_factory=list, max_length=6)
