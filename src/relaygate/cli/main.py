from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markup import escape

from relaygate.application.memory_service import InsightsService, MemoryService, SOPService
from relaygate.application.services import AnalysisOptions, RelayGateService
from relaygate.cli.render import (
    render_doctor,
    render_evidence,
    render_insights,
    render_memories,
    render_report,
    render_sop_report,
)
from relaygate.domain.memory import MemoryCategory, MemoryScope, MemoryStatus
from relaygate.domain.models import DocumentKind
from relaygate.infrastructure.ollama import OllamaStructuredExtractor
from relaygate.infrastructure.workspace import ProjectWorkspace, WorkspaceError, workspace_from_cwd
from relaygate.samples.demo import SCENARIOS, create_demo

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Local-first OFCI interface integrity analysis.",
)
demo_app = typer.Typer(help="Create reproducible demonstration projects.")
document_app = typer.Typer(help="Manage local source documents.")
package_app = typer.Typer(help="Manage equipment packages.")
mcp_app = typer.Typer(help="Expose RelayGate to a local MCP host.")
memory_app = typer.Typer(help="Manage institutional Mind Memory knowledge base.")
sop_app = typer.Typer(help="SOP compliance evaluation tools.")
insights_app = typer.Typer(help="Telemetry, insights, and vendor risk.")
app.add_typer(demo_app, name="demo")
app.add_typer(document_app, name="document")
app.add_typer(package_app, name="package")
app.add_typer(mcp_app, name="mcp")
app.add_typer(memory_app, name="memory")
app.add_typer(sop_app, name="sop")
app.add_typer(insights_app, name="insights")
console = Console()


def fail(error: Exception) -> None:
    console.print(f"[bold red]Error:[/] {escape(str(error))}")
    raise typer.Exit(code=1)


@app.command()
def init(
    path: Annotated[Path, typer.Argument(help="Directory for the new local project.")],
    name: Annotated[str, typer.Option(help="Human-readable project name.")],
) -> None:
    """Create a new empty RelayGate project."""
    try:
        workspace = ProjectWorkspace(path)
        state = workspace.initialize(name)
    except WorkspaceError as error:
        fail(error)
    console.print(f"[green]Created[/] RelayGate project [bold]{state.name}[/] at {workspace.root}")


@demo_app.command("init")
def demo_init(
    path: Annotated[Path, typer.Argument(help="Directory for the demo project.")],
    scenario: Annotated[
        str,
        typer.Option(help="tagged for deterministic baseline; natural for local-LLM extraction."),
    ] = "tagged",
) -> None:
    """Create a reproducible switchgear scenario."""
    try:
        workspace = create_demo(path, scenario)
    except WorkspaceError as error:
        fail(error)
    definition = SCENARIOS[scenario]
    llm_argument = " --llm-mode required" if definition.requires_local_llm else ""
    console.print(f"[green]Created[/] demo project at [bold]{workspace.root}[/]")
    console.print(
        "[dim]Next: Set-Location the directory, then run "
        f"`relaygate analyze --package {definition.package_ref}{llm_argument}`.[/]"
    )


@document_app.command("add")
def document_add(
    source: Annotated[Path, typer.Argument(help="Document to import into the local project.")],
    kind: Annotated[DocumentKind, typer.Option(help="Document role in the package record.")],
) -> None:
    """Copy a document into the local project workspace."""
    try:
        document = workspace_from_cwd().add_document(source, kind)
    except WorkspaceError as error:
        fail(error)
    console.print(f"[green]Added[/] {document.original_name} as [cyan]{document.kind.value}[/]")


@package_app.command("add")
def package_add(
    name: Annotated[str, typer.Option(help="Human-readable equipment package name.")],
    equipment_type: Annotated[str, typer.Option(help="Currently: mv_switchgear.")],
    reference: Annotated[str, typer.Option("--ref", help="Stable package reference.")],
) -> None:
    """Add an equipment package."""
    try:
        package = workspace_from_cwd().add_package(name, equipment_type, reference)
    except WorkspaceError as error:
        fail(error)
    console.print(f"[green]Added[/] package [bold]{package.external_ref}[/] — {package.name}")


@app.command()
def analyze(
    package: Annotated[str, typer.Option(help="Package reference or exact name.")],
    gate: Annotated[
        str, typer.Option(help="Decision point: release, substitution, or shipment.")
    ] = "release",
    llm_mode: Annotated[
        str,
        typer.Option(
            help="off, auto, or required. Auto selects optimal local/cloud capacity."
        ),
    ] = "auto",
    provider: Annotated[
        str,
        typer.Option(help="auto, ollama, gemini, groq, or deterministic."),
    ] = "auto",
    model: Annotated[
        str | None,
        typer.Option(help="Override model name (e.g. qwen3:4b-instruct, gemini-2.5-flash)."),
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")] = False,
) -> None:
    """Analyze a package and render its evidence-backed release gate."""
    try:
        service = RelayGateService(workspace_from_cwd())
        options = AnalysisOptions(gate=gate, llm_mode=llm_mode, provider=provider, model=model)
        if as_json:
            report = service.analyze(package, options)
        else:
            with console.status(
                "[bold cyan]...RelayGate is thinking:[/] [dim]initializing evidence pipeline...[/]",
                spinner="dots",
            ) as status:

                def on_progress(msg: str) -> None:
                    status.update(f"[bold cyan]...RelayGate is thinking:[/] {msg}")

                report = service.analyze(package, options, progress_callback=on_progress)
    except (WorkspaceError, ValueError) as error:
        fail(error)
    if as_json:
        console.print_json(report.model_dump_json())
    else:
        render_report(console, report)


@app.command()
def findings(
    package: Annotated[str, typer.Option(help="Package reference or exact name.")],
    as_json: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")] = False,
) -> None:
    """Show the newest analysis for a package."""
    try:
        report = RelayGateService(workspace_from_cwd()).latest_report(package)
    except WorkspaceError as error:
        fail(error)
    if as_json:
        console.print_json(report.model_dump_json())
    else:
        render_report(console, report)


@app.command()
def evidence(
    finding: Annotated[str, typer.Option(help="Finding ID, for example INT-006.")],
) -> None:
    """Show all retained source evidence for one finding."""
    try:
        _, resolved_finding = RelayGateService(workspace_from_cwd()).finding(finding)
    except WorkspaceError as error:
        fail(error)
    render_evidence(console, resolved_finding)


@app.command()
def clarify(
    finding: Annotated[str, typer.Option(help="Finding ID, for example INT-006.")],
    recipient: Annotated[
        str, typer.Option("--to", help="Recipient role for this human-reviewed draft.")
    ],
) -> None:
    """Generate a clarification draft; it never sends an external message."""
    try:
        draft = RelayGateService(workspace_from_cwd()).clarification_draft(finding, recipient)
    except WorkspaceError as error:
        fail(error)
    console.print(draft)


@app.command()
def doctor() -> None:
    """Check whether the local Ollama runtime and configured model are usable."""
    extractor = OllamaStructuredExtractor()
    render_doctor(console, extractor.health(), extractor.model)


@mcp_app.command("serve")
def mcp_serve() -> None:
    """Serve the optional local stdio MCP adapter."""
    try:
        from relaygate.mcp.server import run

        run()
    except RuntimeError as error:
        fail(error)


# ---------------------------------------------------------------------------
# memory commands
# ---------------------------------------------------------------------------


@memory_app.command("add")
def memory_add(
    content: Annotated[str, typer.Argument(help="Learning or observation to store.")],
    title: Annotated[str, typer.Option(help="Short human-readable title.")],
    scope: Annotated[str, typer.Option(help="package | project | vendor | global")] = "project",
    target: Annotated[str, typer.Option(help="Package ref, vendor name, or '*'.")] = "*",
    category: Annotated[
        str, typer.Option(help="scope_clarification | vendor_behavior | technical_precedent | risk_note")
    ] = "scope_clarification",
    attribution: Annotated[str, typer.Option(help="Source of this knowledge.")] = "User conversation",
) -> None:
    """Propose a new learning for human review before it enters active memory."""
    try:
        ws = workspace_from_cwd()
        card = MemoryService(ws).propose_memory(
            title=title,
            content=content,
            scope=MemoryScope(scope),
            scope_target=target,
            category=MemoryCategory(category),
            source_attribution=attribution,
        )
    except (WorkspaceError, ValueError) as error:
        fail(error)
    console.print(
        f"[bold green]Proposed[/] memory card [cyan]{card.id}[/] — status: [yellow]PENDING REVIEW[/]"
    )
    console.print(
        f" [dim]Review with:[/] relaygate memory approve {card.id}"
        f"  [dim]or[/]  relaygate memory reject {card.id}"
    )


@memory_app.command("list")
def memory_list(
    status: Annotated[
        str | None, typer.Option(help="pending_review | approved | rejected | archived")
    ] = None,
    scope: Annotated[str | None, typer.Option(help="package | project | vendor | global")] = None,
) -> None:
    """List memory cards, optionally filtered by status or scope."""
    try:
        ws = workspace_from_cwd()
        status_filter = MemoryStatus(status) if status else None
        scope_filter = MemoryScope(scope) if scope else None
        memories = MemoryService(ws).list_memories(status=status_filter, scope=scope_filter)
    except (WorkspaceError, ValueError) as error:
        fail(error)
    render_memories(console, memories)


@memory_app.command("approve")
def memory_approve(
    memory_id: Annotated[str, typer.Argument(help="Memory card ID (mem_…).")],
    reviewer: Annotated[str, typer.Option(help="Name of approving reviewer.")] = "Project Lead",
) -> None:
    """Approve a pending memory card — it will now inject into future analyses."""
    try:
        card = MemoryService(workspace_from_cwd()).review_memory(memory_id, "approve", reviewer)
    except WorkspaceError as error:
        fail(error)
    console.print(
        f"[bold green]Approved[/] memory card [cyan]{card.id}[/] — it is now [bold green]ACTIVE[/]."
    )


@memory_app.command("reject")
def memory_reject(
    memory_id: Annotated[str, typer.Argument(help="Memory card ID (mem_…).")],
    reviewer: Annotated[str, typer.Option(help="Name of rejecting reviewer.")] = "Project Lead",
) -> None:
    """Reject a pending memory card so it never influences analysis."""
    try:
        card = MemoryService(workspace_from_cwd()).review_memory(memory_id, "reject", reviewer)
    except WorkspaceError as error:
        fail(error)
    console.print(
        f"[bold red]Rejected[/] memory card [cyan]{card.id}[/] — will not enter active knowledge base."
    )


# ---------------------------------------------------------------------------
# sop commands
# ---------------------------------------------------------------------------


@sop_app.command("list")
def sop_list(
    equipment_type: Annotated[
        str | None, typer.Option(help="Filter by equipment type, e.g. mv_switchgear.")
    ] = None,
) -> None:
    """List registered Standard Operating Procedures."""
    try:
        sops = SOPService(workspace_from_cwd()).list_sops(equipment_type=equipment_type)
    except WorkspaceError as error:
        fail(error)

    from rich.table import Table

    table = Table(
        show_header=True,
        header_style="bold cyan",
        border_style="dim",
        title="[bold]Registered Standard Operating Procedures[/]",
        title_justify="left",
    )
    table.add_column("Code", style="bold white", width=14)
    table.add_column("Title", min_width=36)
    table.add_column("Equipment", width=16)
    table.add_column("Version", width=8)
    table.add_column("Checkpoints", justify="right", width=12)
    for s in sops:
        table.add_row(s.code, s.title, s.equipment_type, s.version, str(len(s.checkpoints)))
    console.print(table)
    console.print("\n [dim]Run `relaygate sop check --package <REF>` to evaluate a package.[/]\n")


@sop_app.command("check")
def sop_check(
    package: Annotated[str, typer.Option(help="Package external reference, e.g. MV-SWGR-A.")],
    sop: Annotated[str, typer.Option(help="SOP code to evaluate against.")] = "SOP-MV-01",
) -> None:
    """Evaluate a package's latest analysis against an SOP."""
    try:
        report = SOPService(workspace_from_cwd()).evaluate_compliance(package, sop)
    except WorkspaceError as error:
        fail(error)
    render_sop_report(console, report)


# ---------------------------------------------------------------------------
# insights commands
# ---------------------------------------------------------------------------


@insights_app.command("show")
def insights_show(
    vendor: Annotated[
        str | None, typer.Option(help="Vendor name to include a risk scorecard.")
    ] = None,
) -> None:
    """Display telemetry summary and optional vendor risk scorecard."""
    try:
        ws = workspace_from_cwd()
        svc = InsightsService(ws)
        summary = svc.get_summary()
        vendor_card = svc.get_vendor_risk_scorecard(vendor) if vendor else None
    except WorkspaceError as error:
        fail(error)
    render_insights(console, summary, vendor_card)


# ---------------------------------------------------------------------------
# portal command
# ---------------------------------------------------------------------------


@app.command()
def chat(
    ask: Annotated[
        str | None,
        typer.Option("--ask", "-q", help="Single natural-language instruction (omit for interactive mode)."),
    ] = None,
    provider: Annotated[
        str, typer.Option(help="auto, ollama, gemini, or groq.")
    ] = "auto",
    model: Annotated[
        str | None, typer.Option(help="Optional model override for natural-language routing.")
    ] = None,
) -> None:
    """Talk to RelayGate in plain English; routes to Mind Memory, SOP, and Analysis tools."""
    try:
        ws = workspace_from_cwd()
        from relaygate.application.chat_service import ChatService

        svc = ChatService(ws, provider=provider, model=model)
    except WorkspaceError as error:
        fail(error)

    def _run_turn(prompt: str) -> None:
        with console.status(
            "[bold cyan]...RelayGate is thinking:[/] [dim]routing request to tools...[/]",
            spinner="dots",
        ):
            resp = svc.handle(prompt)
        console.print(
            f"\n[bold cyan]⚡ Tool:[/] [bold white]{resp.tool}[/] "
            f"[dim](via {resp.router_engine})[/]"
        )
        console.print(f"[green]{resp.summary}[/]\n")

    if ask:
        _run_turn(ask)
        return

    console.print(
        "[bold cyan]⚡ RelayGate Interactive Chat[/] [dim](type 'exit' or Ctrl+C to quit)[/]"
    )
    while True:
        try:
            user_input = console.input("[bold white]you>[/] ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]Goodbye.[/]")
            break
        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit", "q"}:
            break
        _run_turn(user_input)


@app.command()
def portal(
    port: Annotated[int, typer.Option(help="TCP port for the local review portal.")] = 8443,
) -> None:
    """Launch the local package-assurance portal."""
    try:
        ws = workspace_from_cwd()
        from relaygate.portal.server import PortalServer

        server = PortalServer(ws, port=port)
    except WorkspaceError as error:
        fail(error)
    console.print(
        f"[bold cyan]RelayGate Portal[/] running at [underline]http://127.0.0.1:{port}[/]  "
        "[dim](Ctrl+C to stop)[/]"
    )
    server.serve_forever()


if __name__ == "__main__":
    app()
