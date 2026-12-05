# RelayGate

**Evidence-led package assurance for Owner-Furnished, Contractor-Installed (OFCI) equipment.**

RelayGate analyses an equipment package against project documents, identifies interface ownership and verification gaps, and produces a traceable release recommendation. The first supported equipment vertical is **medium-voltage switchgear**.

> RelayGate is decision-support software. It does not provide engineering certification, contractual interpretation, legal advice, or approval to manufacture, ship, install, or energize equipment. A qualified project authority remains responsible for decisions.

---

## Contents

- [Product at a glance](#product-at-a-glance)
- [Screenshots](#screenshots)
- [How a package review works](#how-a-package-review-works)
- [Quick start](#quick-start)
- [Run the sample workflows](#run-the-sample-workflows)
- [Use the local review portal](#use-the-local-review-portal)
- [CLI reference](#cli-reference)
- [Architecture](#architecture)
- [Decision model](#decision-model)
- [Testing and development](#testing-and-development)
- [Security and data handling](#security-and-data-handling)
- [Current scope and roadmap](#current-scope-and-roadmap)
- [Documentation](#documentation)

## Product at a glance

| Capability | What it does |
|---|---|
| Document intake | Reads PDF, TXT, Markdown, JSON and CSV project records |
| Evidence extraction | Identifies requirements, owner statements, exclusions and verification claims |
| Citation validation | Checks that retained quotations occur in the source text |
| Deterministic gate | Applies explicit rules to produce `ready`, `review_required` or `hold` |
| Human review | Supports review of knowledge cards and SOP checkpoint evidence |
| Local model option | Uses Ollama for structured extraction when configured; deterministic mode remains available |
| Integration | Exposes shared application services through the CLI and optional MCP adapter |

The analysis pipeline is deliberately hybrid: language models may help extract candidate claims, but the final release gate is computed by deterministic domain rules.

## Screenshots

Screenshots below were captured from the current portal using the bundled deterministic demonstration workspace.

### Project overview

The overview surfaces package decisions, analysis activity and the issues requiring attention. The appearance control in the top bar supports light and dark themes; hovering previews a theme and clicking selects it persistently.

![RelayGate package assurance overview](docs/screenshots/overview.png)

![RelayGate package assurance dark theme](docs/screenshots/overview-dark.png)

### Evidence review

The evidence workspace presents the finding matrix alongside retained source excerpts, extraction method and confidence metadata.

![RelayGate evidence review](docs/screenshots/evidence-review.png)

### SOP checkpoints

SOP checkpoints expose mandatory criteria individually. A covered interface finding alone is not enough to mark a checkpoint compliant.

![RelayGate SOP checkpoints](docs/screenshots/sop-checkpoints.png)

## How a package review works

```mermaid
flowchart TD
    A[Project specification, PO, scopes and vendor submittal] --> B[Document intake and source-span extraction]
    B --> C[Route source spans to package obligations]
    C --> D[Extract candidate requirement, owner and verification claims]
    D --> E[Validate quotations and source references]
    E --> F[Evaluate deterministic interface rules]
    F --> G{Release gate}
    G -->|Ready| H[Ready for human-authorized next step]
    G -->|Review required| I[Human review / clarification]
    G -->|Hold| J[Resolve critical gap or conflict]
    I --> K[Attach response or new evidence]
    J --> K
    K --> L[Re-analyse package]
    L --> F
```

### Workflow 1 — Analyse a new package

1. Create or open a project workspace.
2. Add the governing specification, purchase order, scope documents and supplier submittal.
3. Register the equipment package and its external reference.
4. Run the analysis in deterministic mode or enable the optional local Ollama extractor.
5. Inspect the gate decision and each interface finding.
6. Open the retained evidence and validate the source excerpts.
7. Resolve unowned, conflicting, unverified or unknown items before the next project milestone.

### Workflow 2 — Investigate a finding

1. Open **Evidence review** in the portal or run `relaygate findings`.
2. Select the package analysis and inspect the finding status, rationale and confidence.
3. Open the source evidence register and check the quoted passage against the original project document.
4. If responsibility or evidence is unresolved, draft a clarification with `relaygate clarify`.
5. A responsible person reviews and sends the clarification outside RelayGate, then adds the response/evidence to the workspace.
6. Re-run the analysis; do not manually override the gate result.

### Workflow 3 — Review an SOP checkpoint

1. Open **SOP checkpoints**.
2. Review each checkpoint's mandatory criteria independently.
3. Confirm that retained evidence explicitly supports each mandatory criterion.
4. Treat missing or ambiguous support as requiring human review.
5. Record the supporting evidence and project-authorized decision in the project record.

### Workflow 4 — Use approved project knowledge

1. Create a proposed Mind Memory card from a project observation.
2. Review its scope, source attribution and content in **Knowledge review**.
3. Approve or reject it as an authorized reviewer.
4. Approved cards can be retrieved as contextual precedent; they are not contractual evidence and must not override current project documents.

## Quick start

### Requirements

- Python 3.11 or newer.
- Windows, macOS or Linux.
- Ollama is optional; the deterministic demo does not require a model runtime.

### Install

```bash
python -m venv .venv

# macOS / Linux
source .venv/bin/activate

# Windows PowerShell
# .\.venv\Scripts\Activate.ps1

python -m pip install -e ".[dev,mcp]"
```

### Run the deterministic demo

```bash
relaygate demo init ./demo-project
cd ./demo-project
relaygate analyze --package MV-SWGR-A --gate release
```

The sample deliberately contains an unresolved controls-point-mapping ownership gap. A `hold` result is expected; this demonstrates that a critical unowned interface blocks release.

### Optional local-model extraction

Install and start [Ollama](https://ollama.com/), then pull the configured model:

```bash
ollama pull qwen3:4b-instruct
relaygate doctor
relaygate analyze --package MV-SWGR-A --gate release --llm-mode auto
```

Configuration can be supplied through environment variables:

```bash
export RELAYGATE_OLLAMA_MODEL="qwen3:4b-instruct"
export RELAYGATE_OLLAMA_BASE_URL="http://127.0.0.1:11434"
export RELAYGATE_OLLAMA_TIMEOUT_SECONDS="240"
export RELAYGATE_OLLAMA_NUM_CTX="4096"
```

PowerShell:

```powershell
$env:RELAYGATE_OLLAMA_MODEL = "qwen3:4b-instruct"
$env:RELAYGATE_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
$env:RELAYGATE_OLLAMA_TIMEOUT_SECONDS = "240"
$env:RELAYGATE_OLLAMA_NUM_CTX = "4096"
```

The CLI keeps completed analysis stages on screen and updates only the current activity line. Ollama uses a 4,096-token context for typical category prompts and raises it automatically for longer inputs. A smaller model such as `qwen3:1.7b` can be selected with `--model qwen3:1.7b` to trade some extraction quality for speed; exact source-quote validation and deterministic gate rules still apply. Actual latency depends on the computer and model, so benchmark the smaller model on your demo documents before relying on it.

### Use Gemini for a faster cloud-backed demo

Gemini support uses `GEMINI_API_KEY` and defaults to `gemini-3.5-flash-lite`. In PowerShell, enter the key through a masked prompt, then run the package analysis:

```powershell
$secureKey = Read-Host "Gemini API key" -AsSecureString
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new("", $secureKey).Password
Remove-Variable secureKey
relaygate analyze --package MV-SWGR-H --gate release --provider gemini --llm-mode required
```

The key stays in the current shell's environment and is not written into RelayGate files. Cloud mode sends the selected source passages and relevant approved memory context to Google's Gemini API; use only data you are permitted to share. The demo fixture contains synthetic project records. Cloud requests are capped at two concurrent evidence categories. Transient 429/5xx and network failures are retried up to four times with exponential backoff and jitter (`RELAYGATE_CLOUD_MAX_RETRIES` can be set from 0 to 6). If cloud extraction still fails, RelayGate checks for the configured local Ollama model and retries that category locally. The report identifies the fallback; every resulting claim still passes citation validation and deterministic gate rules.

LLM-extracted claims are candidates, not trusted facts. RelayGate validates source quotations and applies domain rules before producing the gate decision.

## Run the sample workflows

The natural-language fixture is useful for demonstrating extraction from ordinary contract language rather than tagged fixture records:

```bash
relaygate demo init ./helios-demo --scenario natural
cd ./helios-demo
relaygate analyze --package MV-SWGR-H --llm-mode required
```

`--llm-mode required` requires a working configured model. When a cloud provider is explicitly selected, RelayGate falls back to the configured Ollama model if the cloud endpoint is unavailable or its retries are exhausted. Use the deterministic sample above when running offline.

## Use the local review portal

From an initialized project workspace:

```bash
relaygate portal --port 8443
```

Open [http://127.0.0.1:8443](http://127.0.0.1:8443).

The portal currently provides:

- **Overview:** run totals, gate counts, package analyses and attention items.
- **Packages:** package-level analysis summaries.
- **Evidence review:** findings, rationale, source excerpts and extraction metadata.
- **Knowledge review:** approve or reject proposed Mind Memory cards.
- **SOP checkpoints:** inspect mandatory criteria for configured SOPs.

The portal is a local single-user review surface. It does not yet provide document upload, multi-user collaboration, outbound RFI delivery, scheduling or hosted deployment. Keep it bound to loopback; do not expose it to an untrusted network.

## CLI reference

| Command | Purpose |
|---|---|
| `relaygate init <path> --name <name>` | Create an empty project workspace |
| `relaygate demo init <path>` | Create a reproducible sample workspace |
| `relaygate document add <file> --kind <kind>` | Add a source document |
| `relaygate package add --name <name> --equipment-type mv_switchgear --ref <ref>` | Register an equipment package |
| `relaygate analyze --package <ref> --gate release` | Run package analysis |
| `relaygate findings --package <ref>` | Display latest findings |
| `relaygate evidence --finding <id>` | Display retained source evidence |
| `relaygate clarify --finding <id> --to <role>` | Draft a clarification; does not send it |
| `relaygate doctor` | Check local-model configuration |
| `relaygate portal --port 8443` | Start the local review portal |
| `relaygate mcp serve` | Start the optional stdio MCP adapter |

Run `relaygate --help` or `relaygate <command> --help` for full options.

## Architecture

RelayGate uses a layered architecture. The CLI, portal and MCP adapter call shared application services; domain models and deterministic rules remain independent of the presentation layer.

```text
src/relaygate/
├── domain/              # Domain models, obligations, findings and gate rules
├── application/         # Analysis, memory, SOP and insight services
├── infrastructure/     # Workspace persistence, documents and model adapters
├── cli/                 # Typer-based command-line interface
├── portal/              # Local HTTP server and embedded review UI
└── mcp/                 # Optional MCP adapter over application services

tests/
├── unit/                # Domain, extraction, citation and service tests
├── integration/         # CLI, workspace, SQLite, memory and portal tests
└── contract/            # Ollama and MCP adapter contracts

docs/
├── architecture/        # HLD / LLD and Mind Memory design
├── screenshots/         # Captured portal walkthrough screenshots
├── PRODUCT_ROADMAP.md   # Implemented scope and planned enhancements
└── UI_DESIGN.md         # Layout, navigation and interaction design
```

### Key design principles

- **Deterministic final decisions:** an LLM does not directly decide whether a package can pass its release gate.
- **Evidence-first:** claims retain source references and quotations that are validated against source text.
- **Local-first:** project data and the default workflow run locally.
- **Human governance:** uncertain or conflicting outcomes remain visible for review; proposed memory requires approval.
- **Shared services:** CLI, portal and MCP entry points reuse application services rather than reimplementing domain rules.

See [High-Level Design](docs/architecture/HLD.md), [Low-Level Design](docs/architecture/LLD.md), [Mind Memory HLD](docs/architecture/MIND_MEMORY_HLD.md) and [Mind Memory LLD](docs/architecture/MIND_MEMORY_LLD.md).

## Decision model

The current gate decisions are:

| Decision | Meaning |
|---|---|
| `ready` | No blocking conditions were identified by the configured rules |
| `review_required` | Evidence or interpretation needs an authorized human decision |
| `hold` | A critical unowned or conflicting condition blocks the gate |

Interface findings distinguish states such as `covered`, `unowned`, `conflicting`, `unverified` and `unknown`. A `ready` result is not an engineering approval or authorization to release equipment.

SOP checkpoint evaluation is conservative: every mandatory criterion must have explicit matching retained evidence. The current matching approach is lexical and should not be interpreted as semantic proof of compliance.

## Testing and development

Install all development and optional MCP dependencies:

```bash
python -m pip install -e ".[dev,mcp]"
```

Run the test suite:

```bash
python -m pytest -q
```

Run lint checks:

```bash
python -m ruff check .
```

The repository includes unit, integration and adapter contract tests. Tests that instantiate the MCP server require the optional `mcp` extra.

### Continuous integration

GitHub Actions runs the test suite and Ruff on supported Python versions for pushes and pull requests to `main`. See [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

## Security and data handling

- The portal binds to `127.0.0.1` and is intended for local use only.
- Do not expose the portal directly to the public internet or an untrusted LAN.
- The optional Ollama integration sends extraction prompts to the configured local Ollama endpoint; verify your model/runtime configuration and data-handling requirements.
- Clarification commands create drafts only; they do not send email or external messages.
- Memory approval is a governance action and should be performed by an authorized project reviewer.
- Review original contract and engineering documents before relying on extracted statements.

## Current scope and roadmap

### Implemented in this repository

- Local-first OFCI package analysis, initially for MV switchgear.
- Document ingestion for PDF and common text/structured formats.
- Deterministic and optional Ollama-assisted claim extraction.
- Citation validation and evidence-backed interface findings.
- Release-gate evaluation, CLI, SQLite-backed workspace and optional MCP adapter.
- Mind Memory review, telemetry/insights and local package-assurance portal.
- Mandatory-criterion checks for SOP checkpoints.

### Planned / not yet implemented

- OCR and scanned-document/table/drawing extraction.
- Contractual document precedence, revision lineage and supersession analysis.
- Robust semantic retrieval, contradiction and negation analysis.
- Full RFI/clarification lifecycle and outbound integrations.
- Automated change-impact analysis across revisions and packages.
- Multi-user identity, role-based access and collaborative review.
- Exportable stakeholder reports, vendor analytics validation and milestone-readiness workflows.
- Procurement knowledge graph and conversational procurement interface.

See [Product Roadmap](docs/PRODUCT_ROADMAP.md) for the expanded backlog and [UI Design](docs/UI_DESIGN.md) for interface intent.

## Documentation

- [Product roadmap](docs/PRODUCT_ROADMAP.md)
- [UI design specification](docs/UI_DESIGN.md)
- [Architecture — HLD](docs/architecture/HLD.md)
- [Architecture — LLD](docs/architecture/LLD.md)
- [Mind Memory — HLD](docs/architecture/MIND_MEMORY_HLD.md)
- [Mind Memory — LLD](docs/architecture/MIND_MEMORY_LLD.md)

## License

The package metadata declares Apache-2.0. Add and verify the corresponding license file before publishing a release.
