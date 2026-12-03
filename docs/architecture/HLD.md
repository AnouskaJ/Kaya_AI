# RelayGate — High-Level Design

## 1. Purpose

RelayGate is a local-first command-line agent for an owner-furnished,
contractor-installed (OFCI) equipment package. It asks one operational
question:

> Before a package is released, substituted, or shipped, does every critical
> interface have an accountable party, source evidence, and verification path?

The first supported package is medium-voltage switchgear. The product does not
give legal or engineering approval. It finds evidence-backed gaps for a human
to resolve.

## 2. User and primary workflow

The primary user is a procurement engineer or equipment package manager.

1. Create a local project.
2. Add project documents: specification, purchase order, contractor scope,
   vendor submittal, controls scope, FAT plan, and schedule.
3. Run a release gate for a package.
4. Review covered, unowned, conflicting, and unknown obligations.
5. Open source citations for a finding.
6. Generate a clarification draft for human review.

The agent never sends messages, changes project records, assigns a contractual
owner, or releases equipment automatically.

## 3. Product principles

- **Local first:** project documents, extracted facts, and LLM prompts remain
  on the machine by default.
- **Evidence before language:** every decision must cite a document and text
  location. Unsupported claims are rejected.
- **Deterministic gates:** LLMs propose structured facts; deterministic rules
  decide whether the evidence covers an obligation.
- **Abstention is correct:** ambiguous evidence produces `unknown`, never a
  fabricated assignment.
- **CLI is the product:** the interface is concise, color-coded, scriptable,
  and demo-friendly.
- **Provider independence:** Ollama is the default runtime, but the domain
  engine must also work with no LLM and with future local providers.

## 4. Scope: v0.1

### Included

- Local CLI with `rich` formatting.
- Project initialization and local SQLite state.
- Plain-text, Markdown, JSON, and PDF document ingestion.
- Page or line-based source citations.
- Switchgear interface-obligation template.
- Deterministic requirement coverage, ownership, conflict, and test-path
  checks.
- Ollama-backed structured extraction behind a provider interface.
- A built-in realistic demonstration project.
- JSON output for machine use and an MCP-compatible tool façade.

### Explicitly excluded

- Contract interpretation or legal advice.
- Automatic emails, RFI submission, or PO changes.
- Engineering calculations, relay settings approval, or electrical design
  approval.
- Live ERP, Procore, P6, vendor-portal, or email integration.
- Multi-project authentication, collaboration, and hosted deployment.

## 5. System context

```mermaid
flowchart LR
    U[Procurement engineer] --> CLI[RelayGate CLI]
    CLI --> APP[Application services]
    APP --> INGEST[Document ingestion]
    APP --> LOCAL[Local LLM adapter]
    APP --> ENGINE[Evidence and gate engine]
    APP --> DB[(SQLite + project files)]
    ENGINE --> OUT[Color report / JSON / clarification draft]
    MCP[MCP tool facade] --> APP
    LOCAL --> OLLAMA[Ollama on localhost]
```

## 6. Core architecture

### 6.1 Document ingestion

Documents are copied into a project workspace and normalized into immutable
`SourceSpan` records. A span is a page for PDFs or a line range for text.

### 6.2 Extraction

The extractor returns only schema-validated `EvidenceClaim` objects. A small
deterministic component recognizes explicit `shall`/`must`/`required`
statements as requirement evidence. The local LLM identifies the harder
responsibility, scope-boundary, and verification statements. Each candidate
must include a source span.

### 6.3 Obligation graph

Each package has a small directed graph:

- asset/package;
- required interface obligation;
- source-supported owner assertion;
- source-supported deliverable;
- source-supported verification path.

For v0.1 the graph lives in normalized SQLite tables, avoiding a graph database
without sacrificing traceability.

### 6.4 Gate engine

Rules classify each obligation as:

- `covered` — evidence supports an owner and verification path;
- `unowned` — requirement exists but no source-backed owner exists;
- `conflicting` — two sources assert incompatible ownership or scope;
- `unverified` — owner exists but the required verification path is absent;
- `unknown` — insufficient extraction confidence or ambiguous evidence.

The release result is `ready`, `review_required`, or `hold`.

## 7. Local model strategy

RelayGate uses Ollama at `http://127.0.0.1:11434` and targets
`qwen3:4b-instruct` by default. It is small enough for practical local use
while supporting instruction following and structured outputs. It is not the
decision maker.

The application validates every response against Pydantic schemas, preserves
the cited source span, and falls back to deterministic extraction if Ollama is
not running. A project-level model configuration makes the choice visible in
each audit record.

## 8. Non-functional requirements

| Requirement | Design response |
|---|---|
| Privacy | Local workspace, localhost-only Ollama, no telemetry |
| Reproducibility | Versioned fixtures, deterministic rules, JSON export |
| Reliability | Fail-closed citation validation and model fallback |
| Observability | Run IDs, timing, model metadata, structured audit events |
| Maintainability | Hexagonal modules, typed domain models, narrow interfaces |
| Demo quality | Stable built-in sample, readable color output, no network path |

## 9. Success criteria for the vertical slice

1. A fresh machine can create and analyze the included sample project.
2. The sample identifies at least one intentionally unowned controls interface.
3. Every finding prints evidence references that resolve locally.
4. The same analysis completes without a local model.
5. An Ollama run may enrich extraction but cannot change a result without
   valid, cited claims.

