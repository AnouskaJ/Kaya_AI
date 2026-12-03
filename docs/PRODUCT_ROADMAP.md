# RelayGate Product and Engineering Roadmap

This roadmap separates implemented improvements from capabilities that still require implementation and validation. It is intentionally scoped around the existing local-first OFCI equipment-package workflow.

## Implemented in this iteration

- A package-assurance portal with Overview, Packages, Evidence Review, Knowledge Review, and SOP Checkpoints views.
- Read APIs for workspace overview and analysis runs.
- Finding-level evidence excerpts, source-span identifiers, extractor labels, and extraction confidence in the review UI.
- Individual mandatory-criterion evaluation for SOP checkpoints. A checkpoint cannot be marked compliant merely because its parent interface finding is covered; every mandatory criterion must have an explicit matching retained evidence quote.
- A conservative review-required outcome when evidence for a mandatory criterion is absent. This is not a semantic proof engine: paraphrases and indirect evidence still require human review.
- Memory review lifecycle enforcement: only pending cards can be approved or rejected.
- Vendor performance indicators count only runs and findings attributable to the named vendor. A numeric issue rate is withheld until at least three vendor-specific evaluations exist; the displayed formula and limitations are explicit.
- Loopback-only portal response hardening: no wildcard CORS, same-origin checks for browser mutations, restrictive content-security policy, no-store caching, and MIME/referrer headers.

## Priority 1 — Evidence and correctness

1. **Document authority and revision register**
   - Add revision, effective date, supersedes relationship, approval state, and source authority to document metadata.
   - Configure precedence by project contract rather than assuming that the newest file always governs.
   - Detect superseded source spans and show which findings need re-analysis after a revision.
   - Add RFI, change-order, addendum, and approved-deviation relationships.

2. **Richer document ingestion**
   - Add OCR for scanned PDFs and image-based documents.
   - Preserve page coordinates and bounding boxes for precise highlighting.
   - Add table extraction that preserves row/column headers and merged cells.
   - Add drawing metadata and cross-reference extraction as a separate, validated stage.

3. **Requirement-to-evidence traceability**
   - Introduce stable requirement IDs, obligation-to-source relationships, supplier response mapping, and verification records.
   - Add hybrid retrieval (lexical + embeddings) as candidate discovery only; deterministic citation and policy checks remain authoritative.
   - Detect negation, conditional language, contradictions, and partial compliance.

4. **Confidence calibration and evaluation**
   - Build a human-labelled benchmark covering clear, ambiguous, conflicting, superseded, missing, conditional, and negated evidence.
   - Report extraction precision/recall, citation support rate, false-compliance rate, false-hold rate, review rate, and latency.
   - Calibrate confidence against labelled outcomes. Never present raw LLM self-confidence as a validated probability.

## Priority 2 — Procurement workflow

- RFI / clarification lifecycle: draft, human approval, assignment, response, evidence attachment, re-analysis, and closure.
- Change-impact reports comparing analysis runs and identifying requirements whose status changed.
- Package milestone readiness templates for submittal approval, manufacturing release, FAT, shipment, delivery, installation, and commissioning.
- Excel and PDF exports for requirement traceability, outstanding clarifications, and package release review.
- Role-based collaboration for owner, GC, contractor, vendor, and approver roles. Vendors must not approve their own compliance findings.

## Priority 3 — Intelligence and integrations

- Mind Memory retrieval with explicit provenance and scope. Precedents may suggest questions but must never override current governing project documents.
- Procurement knowledge graph connecting packages, requirements, revisions, vendors, responsibilities, evidence, RFIs, tests, and milestones.
- Conversational assistant that calls application services and returns source-backed results; it must not independently invent gate decisions.
- Vendor analytics based on vendor-specific sample sizes and transparent observed metrics. Avoid a single risk score until it is validated against outcomes.
- Versioned REST API, async job processing, structured observability, backup/restore, and integration adapters for project systems.

## Product safety principles

- Missing evidence is not evidence of compliance.
- A model-generated claim is not a contractual determination.
- Current governing documents take precedence over historical memory.
- High-criticality ambiguity must be escalated to a qualified human reviewer.
- Every displayed finding must preserve provenance and an auditable path to the source.
- Vendor risk indicators must show sample size, underlying counts, and limitations.
