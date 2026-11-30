"""Natural-language Chat & Tool-Calling Router for RelayGate.

Allows users to type plain English in `relaygate chat` or `POST /api/chat`
such as:
- "can you add this context of apex dcim exclusion in mind memory"
- "check SOP compliance for MV-SWGR-A"
- "analyze package MV-SWGR-A"
- "show vendor risk for Apex Electrical"

Uses local Ollama or configured Cloud LLM (Gemini/Groq) when available to
classify intent & extract structured tool arguments, with a deterministic
fallback parser so common commands still work even offline without an LLM.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx
from pydantic import BaseModel, Field

from relaygate.application.memory_service import InsightsService, MemoryService, SOPService
from relaygate.application.services import AnalysisOptions, RelayGateService
from relaygate.domain.memory import MemoryCategory, MemoryScope
from relaygate.infrastructure.cloud_llm import CloudLLMExtractor
from relaygate.infrastructure.ollama import OllamaStructuredExtractor
from relaygate.infrastructure.workspace import ProjectWorkspace, WorkspaceError


class ChatToolPlan(BaseModel):
    tool: str = Field(
        description=(
            "One of: propose_memory_context, query_mind_memory, evaluate_sop_compliance, "
            "analyze_package_interfaces, get_vendor_risk_insights, get_finding_evidence, "
            "draft_interface_clarification, help"
        )
    )
    args: dict[str, Any] = Field(default_factory=dict)
    explanation: str = ""


class ChatResponse(BaseModel):
    tool: str
    summary: str
    result: Any = None
    router_engine: str = "deterministic"


_TOOL_SYSTEM_PROMPT = """You are RelayGate's local tool-routing assistant.
Given a user message, pick the single best tool and extract JSON arguments.
Available tools:
1. propose_memory_context: args {"title": str, "content": str, "scope": "package|project|vendor|global", "target": str}
   Use when user wants to add/save/remember a learning, exclusion, note, or context to Mind Memory.
2. query_mind_memory: args {"topic": str|null, "vendor": str|null}
   Use when user asks what is stored in Mind Memory.
3. evaluate_sop_compliance: args {"package_ref": str, "sop_code": "SOP-MV-01"}
   Use when user asks to check SOP compliance.
4. analyze_package_interfaces: args {"package_ref": str, "gate": "release|substitution|shipment"}
   Use when user asks to analyze or check release readiness of a package.
5. get_vendor_risk_insights: args {"vendor_name": str}
   Use when user asks for vendor/contractor risk or insights.
6. get_finding_evidence: args {"finding_id": str}
   Use when user asks for evidence on a finding like INT-006.
7. draft_interface_clarification: args {"finding_id": str, "recipient_role": str}
   Use when user asks to draft a clarification/RFI for a finding.
8. help: args {}
   Use for greetings or unclear requests.

Return ONLY valid JSON: {"tool": "...", "args": {...}, "explanation": "..."}."""


class ChatService:
    """Translates natural language prompts into RelayGate tool executions."""

    def __init__(
        self,
        workspace: ProjectWorkspace,
        *,
        provider: str = "auto",
        model: str | None = None,
    ) -> None:
        self.workspace = workspace
        self.provider = provider
        self.model = model

    def _route_with_llm(self, message: str) -> tuple[ChatToolPlan, str] | None:
        # 1. Try local Ollama first unless cloud provider explicitly requested
        if self.provider in {"auto", "ollama"}:
            ollama = OllamaStructuredExtractor(model=self.model)
            health = ollama.health()
            if health.reachable and ollama.model in health.models:
                try:
                    resp = httpx.post(
                        f"{ollama.base_url}/api/chat",
                        json={
                            "model": ollama.model,
                            "stream": False,
                            "think": False,
                            "format": ChatToolPlan.model_json_schema(),
                            "messages": [
                                {"role": "system", "content": _TOOL_SYSTEM_PROMPT},
                                {"role": "user", "content": message},
                            ],
                            "options": {"temperature": 0.0},
                        },
                        timeout=30.0,
                    )
                    resp.raise_for_status()
                    content = resp.json()["message"]["content"]
                    return ChatToolPlan.model_validate_json(content), f"ollama:{ollama.model}"
                except Exception:
                    pass

        # 2. Try Cloud LLM if configured
        for prov, env_key in (("groq", "GROQ_API_KEY"), ("gemini", "GEMINI_API_KEY")):
            if self.provider in {"auto", prov} and os.getenv(env_key):
                try:
                    cloud = CloudLLMExtractor(provider=prov, model=self.model)
                    raw = cloud.generate_text(message, system_prompt=_TOOL_SYSTEM_PROMPT)
                    cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
                    return ChatToolPlan.model_validate_json(cleaned), f"{prov}:{cloud.model}"
                except Exception:
                    pass

        return None

    def _route_deterministic(self, message: str) -> ChatToolPlan:
        text = message.strip()
        lower = text.lower()

        # Memory query intent (check before memory-add so "what is in mind memory" never proposes a card)
        if "memory" in lower and any(w in lower for w in ("list", "show", "query", "what", "get")):
            return ChatToolPlan(tool="query_mind_memory", args={})

        # Memory add intent
        if any(kw in lower for kw in ("remember", "add context", "add this context", "save learning", "propose memory")) or (
            "mind memory" in lower and any(v in lower for v in ("add", "save", "store", "propose", "record"))
        ):
            # Extract quoted or trailing context
            cleaned = re.sub(
                r"^(can you |please )?(add|save|store|remember)( this)?( context( of)?)?\s*",
                "",
                text,
                flags=re.IGNORECASE,
            )
            cleaned = re.sub(r"\s*(to|in|into) mind memory\.?$", "", cleaned, flags=re.IGNORECASE).strip()
            content = cleaned or text
            words = content.split()
            title = " ".join(words[:6]).rstrip(".,;:") or "Conversation Learning"
            scope = MemoryScope.VENDOR.value if any(w in lower for w in ("vendor", "apex", "contractor", "supplier")) else MemoryScope.PROJECT.value
            target = "Apex Electrical" if "apex" in lower else "*"
            return ChatToolPlan(
                tool="propose_memory_context",
                args={"title": title, "content": content, "scope": scope, "target": target},
                explanation="Detected request to store context in Mind Memory.",
            )

        # SOP check intent
        if "sop" in lower or "compliance" in lower:
            pkg_match = re.search(r"\b([A-Z]{2,}-[A-Z0-9-]+)\b", text)
            pkg = pkg_match.group(1) if pkg_match else self._default_package_ref()
            return ChatToolPlan(
                tool="evaluate_sop_compliance",
                args={"package_ref": pkg, "sop_code": "SOP-MV-01"},
            )

        # Finding evidence intent
        finding_match = re.search(r"\b(INT-\d+)\b", text, re.IGNORECASE)
        if finding_match and any(w in lower for w in ("clarif", "rfi", "draft", "email")):
            return ChatToolPlan(
                tool="draft_interface_clarification",
                args={"finding_id": finding_match.group(1).upper(), "recipient_role": "Electrical Contractor"},
            )
        if finding_match:
            return ChatToolPlan(
                tool="get_finding_evidence",
                args={"finding_id": finding_match.group(1).upper()},
            )

        # Vendor risk intent
        if "vendor" in lower or "risk" in lower:
            vendor = "Apex Electrical" if "apex" in lower else text.split()[-1].strip("?.!")
            return ChatToolPlan(tool="get_vendor_risk_insights", args={"vendor_name": vendor})

        # Analyze intent
        if any(w in lower for w in ("analyze", "analyse", "gate", "check package", "readiness")):
            pkg_match = re.search(r"\b([A-Z]{2,}-[A-Z0-9-]+)\b", text)
            pkg = pkg_match.group(1) if pkg_match else self._default_package_ref()
            return ChatToolPlan(tool="analyze_package_interfaces", args={"package_ref": pkg})

        return ChatToolPlan(tool="help", args={})

    def _default_package_ref(self) -> str:
        state = self.workspace.load_state()
        if state.packages:
            return state.packages[0].external_ref
        return "MV-SWGR-A"

    def handle(self, message: str) -> ChatResponse:
        routed = self._route_with_llm(message)
        if routed is not None:
            plan, engine = routed
        else:
            plan = self._route_deterministic(message)
            engine = "deterministic"

        tool = plan.tool
        args = plan.args

        try:
            if tool == "propose_memory_context":
                scope_raw = str(args.get("scope", "project")).lower()
                scope = MemoryScope(scope_raw) if scope_raw in {s.value for s in MemoryScope} else MemoryScope.PROJECT
                card = MemoryService(self.workspace).propose_memory(
                    title=str(args.get("title") or "Conversation Learning"),
                    content=str(args.get("content") or message),
                    scope=scope,
                    scope_target=str(args.get("target") or "*"),
                    category=MemoryCategory.SCOPE_CLARIFICATION,
                    source_attribution="RelayGate Chat",
                )
                return ChatResponse(
                    tool=tool,
                    router_engine=engine,
                    summary=f"Proposed memory card {card.id} ({card.title}) — status: PENDING REVIEW. Approve with `relaygate memory approve {card.id}` or in the Portal.",
                    result=card.model_dump(mode="json"),
                )

            if tool == "query_mind_memory":
                cards = MemoryService(self.workspace).list_memories()
                return ChatResponse(
                    tool=tool,
                    router_engine=engine,
                    summary=f"Found {len(cards)} Mind Memory card(s).",
                    result=[c.model_dump(mode="json") for c in cards],
                )

            if tool == "evaluate_sop_compliance":
                pkg = str(args.get("package_ref") or self._default_package_ref())
                sop_code = str(args.get("sop_code") or "SOP-MV-01")
                report = SOPService(self.workspace).evaluate_compliance(pkg, sop_code)
                return ChatResponse(
                    tool=tool,
                    router_engine=engine,
                    summary=f"SOP {report.sop_code} for {report.package_ref}: {report.overall_status.upper()} ({len(report.findings)} checkpoints).",
                    result=report.model_dump(mode="json"),
                )

            if tool == "analyze_package_interfaces":
                pkg = str(args.get("package_ref") or self._default_package_ref())
                gate = str(args.get("gate") or "release")
                report = RelayGateService(self.workspace).analyze(
                    pkg, AnalysisOptions(gate=gate, llm_mode="auto")
                )
                return ChatResponse(
                    tool=tool,
                    router_engine=engine,
                    summary=f"Package {report.package.external_ref} {report.gate.upper()} gate: {report.decision.value.upper()} ({len(report.findings)} findings).",
                    result=report.model_dump(mode="json"),
                )

            if tool == "get_vendor_risk_insights":
                vendor = str(args.get("vendor_name") or "Apex Electrical")
                card = InsightsService(self.workspace).get_vendor_risk_scorecard(vendor)
                return ChatResponse(
                    tool=tool,
                    router_engine=engine,
                    summary=f"Vendor {card.vendor_name}: {card.total_evaluations} evaluations, {card.unowned_count} unowned, {card.conflict_count} conflicting.",
                    result=card.model_dump(mode="json"),
                )

            if tool == "get_finding_evidence":
                fid = str(args.get("finding_id") or "")
                _, finding = RelayGateService(self.workspace).finding(fid)
                return ChatResponse(
                    tool=tool,
                    router_engine=engine,
                    summary=f"Finding {finding.id} ({finding.status.value.upper()}): {len(finding.evidence)} claim(s) cited.",
                    result=finding.model_dump(mode="json"),
                )

            if tool == "draft_interface_clarification":
                fid = str(args.get("finding_id") or "")
                role = str(args.get("recipient_role") or "Contractor")
                draft = RelayGateService(self.workspace).clarification_draft(fid, role)
                return ChatResponse(
                    tool=tool,
                    router_engine=engine,
                    summary=f"Drafted clarification for {fid} (not sent):",
                    result={"finding_id": fid, "draft": draft},
                )

            return ChatResponse(
                tool="help",
                router_engine=engine,
                summary=(
                    "Try asking me to:\n"
                    "• 'Add this context of Apex DCIM exclusion in mind memory'\n"
                    "• 'Analyze package MV-SWGR-A'\n"
                    "• 'Check SOP compliance for MV-SWGR-A'\n"
                    "• 'Show evidence for INT-006'\n"
                    "• 'Show vendor risk for Apex Electrical'"
                ),
                result=json.loads("{}"),
            )
        except WorkspaceError as error:
            return ChatResponse(tool=tool, router_engine=engine, summary=f"Error: {error}")
