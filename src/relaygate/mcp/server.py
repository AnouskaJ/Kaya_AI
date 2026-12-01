from __future__ import annotations

from pathlib import Path
from typing import Any

from relaygate.application.memory_service import InsightsService, MemoryService, SOPService
from relaygate.application.services import AnalysisOptions, RelayGateService
from relaygate.infrastructure.workspace import ProjectWorkspace


def _service(project_path: str) -> RelayGateService:
    return RelayGateService(ProjectWorkspace(Path(project_path)))


def _workspace(project_path: str) -> ProjectWorkspace:
    return ProjectWorkspace(Path(project_path))


def _as_json(value: Any) -> dict[str, Any]:
    return value.model_dump(mode="json")


def build_server() -> Any:
    """Build a stdio MCP server without coupling domain logic to MCP.

    The optional `mcp` extra is intentionally imported here, not during normal
    CLI startup. That keeps the core local analysis command usable on a
    minimal offline installation.
    """
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as error:
        raise RuntimeError(
            "MCP support is optional. Install it with `python -m pip install -e .[mcp]`."
        ) from error

    server = FastMCP("RelayGate")

    # ------------------------------------------------------------------
    # Existing tools (3)
    # ------------------------------------------------------------------

    @server.tool()
    def analyze_package_interfaces(
        project_path: str,
        package_ref: str,
        gate: str = "release",
        llm_mode: str = "auto",
    ) -> dict[str, Any]:
        """Analyze an OFCI package and return a source-backed release-gate report."""
        report = _service(project_path).analyze(
            package_ref, AnalysisOptions(gate=gate, llm_mode=llm_mode)
        )
        return _as_json(report)

    @server.tool()
    def get_finding_evidence(project_path: str, finding_id: str) -> dict[str, Any]:
        """Return the full cited evidence bundle for an existing finding."""
        report, finding = _service(project_path).finding(finding_id)
        return {
            "analysis_id": report.id,
            "package_ref": report.package.external_ref,
            "finding": _as_json(finding),
        }

    @server.tool()
    def draft_interface_clarification(
        project_path: str,
        finding_id: str,
        recipient_role: str,
    ) -> dict[str, str]:
        """Create an unsent clarification draft for human review."""
        draft = _service(project_path).clarification_draft(finding_id, recipient_role)
        return {"finding_id": finding_id, "draft": draft, "delivery": "not_sent"}

    # ------------------------------------------------------------------
    # Mind Memory & SOP tools (4)
    # ------------------------------------------------------------------

    @server.tool()
    def query_mind_memory(
        project_path: str,
        topic: str,
        vendor: str | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve approved organisational memory cards relevant to a package or vendor.

        Args:
            project_path: Absolute path to the RelayGate project directory.
            topic: Package external_ref or free-text search topic.
            vendor: Optional vendor / contractor name to narrow results.
        """
        cards = MemoryService(_workspace(project_path)).query_active_memories(
            package_ref=topic,
            vendor_name=vendor,
        )
        return [_as_json(c) for c in cards]

    @server.tool()
    def propose_memory_context(
        project_path: str,
        title: str,
        content: str,
        scope: str = "project",
        target: str = "*",
    ) -> dict[str, Any]:
        """Propose a new learning or contractor observation for human review.

        The card enters PENDING_REVIEW state and becomes active only after a
        human approves it via `relaygate memory approve` or the portal.

        Args:
            project_path: Absolute path to the RelayGate project directory.
            title: Short descriptive title for the memory card.
            content: Full learning or observation text.
            scope: One of package | project | vendor | global.
            target: Package ref, vendor name, or '*' for project-wide scope.
        """
        from relaygate.domain.memory import MemoryScope

        card = MemoryService(_workspace(project_path)).propose_memory(
            title=title,
            content=content,
            scope=MemoryScope(scope),
            scope_target=target,
            source_attribution="Kaya Amber MCP agent",
        )
        return _as_json(card)

    @server.tool()
    def evaluate_sop_compliance(
        project_path: str,
        package_ref: str,
        sop_code: str = "SOP-MV-01",
    ) -> dict[str, Any]:
        """Verify package evidence against standard operating procedure checkpoints.

        Args:
            project_path: Absolute path to the RelayGate project directory.
            package_ref: Package external reference (e.g. MV-SWGR-A).
            sop_code: SOP code to evaluate against (default SOP-MV-01).
        """
        report = SOPService(_workspace(project_path)).evaluate_compliance(package_ref, sop_code)
        return _as_json(report)

    @server.tool()
    def get_vendor_risk_insights(
        project_path: str,
        vendor_name: str,
    ) -> dict[str, Any]:
        """Return historical risk scorecard and exclusion patterns for a supplier.

        Args:
            project_path: Absolute path to the RelayGate project directory.
            vendor_name: Contractor or vendor name to profile.
        """
        scorecard = InsightsService(_workspace(project_path)).get_vendor_risk_scorecard(vendor_name)
        return _as_json(scorecard)

    return server


def run() -> None:
    build_server().run()
