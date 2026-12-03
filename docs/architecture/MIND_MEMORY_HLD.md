# RelayGate Mind Memory & SOP Engine — High-Level Design (HLD)

## 1. Purpose

The **RelayGate Mind Memory & SOP Engine** transforms RelayGate from an episodic, stateless contract evaluator into a **continual-learning organizational intelligence platform** for complex equipment procurement (OFCI).

In enterprise construction and data center procurement, the highest risks do not come from a lack of documents; they come from **loss of institutional context**:
- *Contractor Exclusion Traps:* Subcontractor X repeatedly excludes BMS gateway programming across three data center projects, but each new project team falls into the same gap.
- *Tribal Agreements:* During project meetings, engineers agree on scope compromises (e.g., "General Contractor will furnish anchor bolts"), but these agreements live in email threads and are forgotten during release gates.
- *SOP Divergence:* Corporate engineering standards (Standard Operating Procedures and Runbooks) are ignored because project teams evaluate only vendor submittals against basic purchase orders.

The Mind Memory system provides:
1. **Governed Human-in-the-Loop Memory:** A staged candidate pipeline where conversational learnings and contractor patterns are triaged by humans before becoming active knowledge, preventing hallucination compounding.
2. **Standard Operating Procedures (SOPs) & Runbooks:** Direct grounding of interface gates against approved corporate standards and commissioning checklists.
3. **Statistical Execution Insights:** Telemetry tracking recurring contract scope failures, vendor risk index, hold duration, and gate resolution velocity.

---

## 2. System Context

```mermaid
flowchart TD
    subgraph Users [Stakeholders & Orchestrator]
        ENG[Procurement Engineer / PM]
        AMBER[Kaya AI - Amber Orchestrator via MCP]
    end

    subgraph InterfaceLayer [Interaction Interfaces]
        CLI[RelayGate CLI - Rich Terminal UI]
        PORTAL[Mind Memory Review Portal - Web UI]
        MCP_SERVER[FastMCP Stdio Server]
    end

    subgraph ServiceLayer [Application Orchestration Services]
        MEM_SVC[Memory Service]
        SOP_SVC[SOP & Runbook Service]
        INSIGHT_SVC[Statistical Insights Service]
        GATE_SVC[RelayGate Analysis Engine]
    end

    subgraph DomainCore [Domain Core & Policies]
        MEM_MODEL[Memory Cards & Scopes]
        SOP_MODEL[SOP Rules & Checkpoints]
        TELEMETRY_MODEL[Execution Telemetry & Risk Metrics]
        LOCAL_LLM[Ollama Local Model Adapter]
    end

    subgraph Persistence [Local Persistence Layer - SQLite]
        DB[(.relaygate/relaygate.sqlite3)]
        STAGE_TBL[(memory_cards - STAGED)]
        ACTIVE_TBL[(memory_cards - ACTIVE)]
        SOP_TBL[(sops & runbook_steps)]
        TELEMETRY_TBL[(telemetry_events)]
    end

    ENG --> CLI
    ENG --> PORTAL
    AMBER --> MCP_SERVER

    CLI --> MEM_SVC & SOP_SVC & INSIGHT_SVC & GATE_SVC
    PORTAL --> MEM_SVC & SOP_SVC & INSIGHT_SVC
    MCP_SERVER --> MEM_SVC & SOP_SVC & INSIGHT_SVC & GATE_SVC

    MEM_SVC & SOP_SVC & INSIGHT_SVC & GATE_SVC --> DOMAIN[Domain Core & Local LLM]
    MEM_SVC & SOP_SVC & INSIGHT_SVC & GATE_SVC --> Persistence
```

---

## 3. The 3-Tier Staged Memory Architecture

Autonomous self-writing memory in LLM systems often degrades through hallucinations and drift. RelayGate implements a **Strict Human-in-the-Loop 3-Tier Memory Architecture**:

```mermaid
flowchart LR
    subgraph Tier1 [Tier 1: Ephemeral Working Memory]
        IN[Session Conversation / Analysis Run]
    end

    subgraph Tier2 [Tier 2: Staged Memory Buffer]
        CANDIDATE[Candidate Memory Card\nStatus: PENDING_REVIEW\nConfidence + Source Attribution]
    end

    subgraph HumanGovernance [Human Governance Boundary]
        REVIEW[Portal Review & Triage\nApprove / Edit / Scope / Reject]
    end

    subgraph Tier3 [Tier 3: Verified Active Knowledge Base]
        ACTIVE[Active Memory Store\nScoped: Package | Project | Vendor | Global]
    end

    IN -->|User prompt 'Remember that...' or LLM extraction| CANDIDATE
    CANDIDATE --> REVIEW
    REVIEW -->|Approved| ACTIVE
    ACTIVE -->|Context Injection on next run| IN
```

### 3.1 Memory Scopes
- **Package Scope:** Precedent or decision applies only to a specific serial asset (e.g., `MV-SWGR-A`).
- **Project Scope:** Rule applies across the entire facility (e.g., `Project Atlas`).
- **Vendor Scope:** Knowledge tied to a specific contractor across all packages (e.g., `Apex Electrical Contracting`).
- **Global / Fleet Scope:** Enterprise-wide standard policy (e.g., All Medium-Voltage Switchgear projects).

---

## 4. SOP & Runbook Engine

In addition to evaluating document-to-document interfaces, the agent conducts **Dual-Pass Evaluation**:

1. **Pass 1: Interface Integrity Gate:** Does every required interface have an owner and verification path evidenced in the contract?
2. **Pass 2: Corporate SOP Compliance Gate:** Does the evidenced execution plan satisfy organizational Standard Operating Procedures?

Example Switchgear SOP checkpoints:
- *SOP-MV-01 (Clearance & Anchorage):* Minimum front working clearance of 48 inches must be verified prior to pad pour.
- *SOP-MV-02 (Controls Gateway):* Modbus/BACnet point map must be validated against DCIM naming conventions at least 30 days before FAT.
- *SOP-MV-03 (FAT Exception Sign-Off):* Any Category 1 factory exception requires written sign-off from the Principal Electrical Engineer before shipment authorization.

---

## 5. Statistical Telemetry & Execution Insights

Every run, human clarification, memory approval, and gate outcome records an immutable audit event in SQLite:

- **Vendor Risk Index:** Measures historical scope exclusions and missing verification paths per subcontractor.
- **Interface Bottleneck Heatmap:** Identifies which interfaces fail release gates most frequently across the fleet.
- **Resolution Velocity:** Tracks calendar days taken from `HOLD` to `READY` once clarification drafts are dispatched.

---

## 6. Local-First & Enterprise Governance Principles

- **Zero Cloud Leakage:** All memory cards, contractor learnings, and SOPs live in the local project SQLite database.
- **Attribution & Lineage:** Every memory card records who proposed it, which document or conversation spawned it, and who approved it.
- **Deterministic Override:** Even when memory context is injected, deterministic gate rules govern the final release decision.
