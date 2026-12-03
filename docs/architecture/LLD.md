# RelayGate — Low-Level Design

## 1. Technology decisions

| Layer | Choice | Reason |
|---|---|---|
| Runtime | Python 3.11 | Available locally; excellent typed CLI/document ecosystem |
| CLI | Typer + Rich | Typed commands and stable, readable terminal output |
| Validation | Pydantic v2 | Strict boundaries around LLM and persistence data |
| Persistence | SQLite | Portable, inspectable, zero-server local project store |
| Documents | pypdf + text readers | Page-preserving PDF extraction; no cloud OCR dependency |
| LLM runtime | Ollama localhost API | Local model execution and JSON-schema-constrained output |
| Tests | pytest | Fast unit and end-to-end fixture testing |
| MCP | Official Python MCP SDK, optional extra | Lets Amber call the same application service |

## 2. Repository layout

```text
relaygate/
  src/relaygate/
    cli/              # Commands and Rich renderers only
    application/      # Use cases and orchestration
    domain/           # Entities, enums, policies, ports
    infrastructure/   # SQLite, files, PDF, Ollama adapters
    mcp/              # Optional MCP server adapter
    samples/          # Built-in safe demo project generator
  tests/
    unit/
    integration/
  docs/architecture/
  pyproject.toml
```

Dependencies point inward only:

```text
CLI / MCP -> application -> domain <- infrastructure
```

## 3. Domain model

### 3.1 Enumerations

```text
DocumentKind: specification | purchase_order | contractor_scope |
              vendor_submittal | controls_scope | fat_plan | schedule

InterfaceKind: physical | electrical | controls | logistics |
               commissioning | commercial

FindingStatus: covered | unowned | conflicting | unverified | unknown

GateDecision: ready | review_required | hold
```

### 3.2 Entities

```text
Project(id, name, root_path, created_at)
Package(id, project_id, name, equipment_type, external_ref)
Document(id, project_id, kind, original_name, content_sha256, imported_at)
SourceSpan(id, document_id, locator, text)
Obligation(id, package_id, key, interface_kind, title, required_outcome,
           criticality)
EvidenceClaim(id, obligation_key, claim_type, value, source_span_id,
              confidence, extractor)
Finding(id, obligation_id, status, rationale, confidence)
AnalysisRun(id, project_id, package_id, gate, model_name, started_at,
            completed_at, decision)
```

An `EvidenceClaim` is intentionally narrower than a free-form model response.
Supported `claim_type` values in v0.1 are `requirement`, `owner`,
`scope_exclusion`, `verification`, and `asset_alias`.

## 4. Obligation template

The `mv_switchgear_v1` template ships as JSON and defines a small stable set of
obligations, rather than asking a model to invent the review scope.

```json
{
  "key": "controls.point_mapping",
  "interface_kind": "controls",
  "required_outcome": "BMS/DCIM point mapping and functional verification",
  "criticality": "high",
  "requires_owner": true,
  "requires_verification": true,
  "keywords": ["BMS", "DCIM", "point mapping", "gateway", "alarm"]
}
```

Initial template obligations:

1. delivery and custody;
2. rigging and placement;
3. foundation, anchorage, and clearances;
4. incoming and outgoing electrical terminations;
5. grounding;
6. controls point mapping;
7. controls programming and alarm verification;
8. FAT witness/acceptance;
9. commissioning support;
10. O&M manuals, training, and warranty handover.

## 5. Rule evaluation

Rules never use model prose. They use claims that passed citation validation.

```text
if no requirement claim for obligation:
  status = unknown
elif exclusion conflicts with an owner claim:
  status = conflicting
elif no owner claim:
  status = unowned
elif obligation.requires_verification and no verification claim:
  status = unverified
elif claim confidences below configured threshold:
  status = unknown
else:
  status = covered
```

Gate aggregation:

```text
any high-criticality unowned/conflicting -> hold
any unowned/conflicting/unverified/unknown -> review_required
otherwise -> ready
```

## 6. Extraction pipeline

1. Read every document into page or line scoped spans.
2. Apply deterministic keyword routing to select spans relevant to an
   obligation.
3. Invoke the configured extractor with only the routed spans and strict JSON
   schema.
4. Verify every returned span ID and quote against original local text.
5. Reject claims with a missing or non-exact citation, irrelevant interface
   keyword, inadequate confidence, or language inconsistent with the claimed
   evidence role.
6. Persist accepted claims with extractor, model, prompt version, and timing.
7. Apply deterministic rule engine.

The no-LLM implementation creates claims from deliberately marked fixture
records and keyword patterns. This provides a stable offline test baseline.

## 7. Ollama adapter

`OllamaStructuredExtractor` uses `POST /api/chat` with:

- localhost base URL only by default;
- model name from `relaygate.toml`;
- `stream: false`;
- `think: false` and a bounded extraction output, so Qwen's optional reasoning
  mode is not mistaken for evidence extraction;
- `format` set to a JSON schema;
- explicit timeout; no automatic retry in CLI mode;
- no hidden chain-of-thought persisted or displayed.

The adapter receives a `StructuredExtractionRequest` and returns
`list[EvidenceClaimDraft]`. It cannot call arbitrary tools or files.

Failure behavior:

- connection error: log `model_unavailable`, use deterministic extractor;
- invalid JSON/schema: discard response and mark extractor failure;
- unsupported citation: discard individual claim;
- model timeout: do not retry more than once in CLI mode.

## 8. SQLite schema

Schema migrations are append-only SQL files. Each local project stores state in
`.relaygate/relaygate.db`.

```sql
CREATE TABLE documents (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  original_name TEXT NOT NULL,
  content_sha256 TEXT NOT NULL,
  imported_at TEXT NOT NULL
);

CREATE TABLE source_spans (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL,
  locator TEXT NOT NULL,
  text TEXT NOT NULL
);

CREATE TABLE analysis_runs (
  id TEXT PRIMARY KEY,
  package_id TEXT NOT NULL,
  gate TEXT NOT NULL,
  model_name TEXT,
  decision TEXT NOT NULL,
  started_at TEXT NOT NULL,
  completed_at TEXT
);
```

The first implemented schema uses the `project_meta`, `packages`, `documents`,
and `analysis_runs` tables. A temporary JSON workspace is automatically
migrated on first access; it is left untouched as a recovery copy.

## 9. CLI contract

```text
relaygate init --name "Project Atlas"
relaygate demo init ./demo-project
relaygate document add --kind specification ./switchgear-spec.pdf
relaygate package add --name "MV Switchgear A" --equipment-type mv_switchgear
relaygate analyze --package MV-SWGR-A --gate release
relaygate findings --package MV-SWGR-A
relaygate evidence --finding INT-014
relaygate clarify --finding INT-014 --to "controls contractor"
relaygate doctor
relaygate mcp serve
```

Output semantics:

- green: `covered` / `ready`;
- yellow: `unknown`, `unverified`, `review_required`;
- red: `unowned`, `conflicting`, `hold`;
- blue: document, evidence, or action metadata.

Every command supports `--json` for scripts and tests.

## 10. MCP tool contracts

The MCP adapter calls application services; it does not implement rules.

```text
analyze_package_interfaces(package_ref, gate) -> AnalysisResult
get_finding_evidence(analysis_id, finding_id) -> EvidenceBundle
draft_interface_clarification(analysis_id, finding_ids, recipient_role)
  -> ClarificationDraft
```

MCP tools are read-only except draft generation. The server binds to localhost
by default and requires an explicit opt-in for other interfaces.

## 11. Test plan

- Unit tests: rule evaluation, citation validation, command helpers.
- Integration tests: sample project through CLI commands.
- Contract tests: schema validation for Ollama responses and MCP output.
- Failure tests: offline model, invalid JSON, unsupported citations, conflicts,
  and ambiguous evidence.
- Snapshot tests: color-free `--json` analysis output.

