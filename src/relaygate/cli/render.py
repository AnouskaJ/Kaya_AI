from __future__ import annotations

from collections import Counter

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from relaygate.domain.memory import (
    MemoryCard,
    MemoryStatus,
    SOPComplianceReport,
    TelemetrySummary,
    VendorRiskScorecard,
)
from relaygate.domain.models import AnalysisReport, Finding, FindingStatus
from relaygate.infrastructure.ollama import OllamaHealth

STATUS_STYLE = {
    FindingStatus.COVERED: "bold green",
    FindingStatus.UNOWNED: "bold red",
    FindingStatus.CONFLICTING: "bold red",
    FindingStatus.UNVERIFIED: "bold yellow",
    FindingStatus.UNKNOWN: "yellow",
}

DECISION_STYLE = {
    "ready": "bold green",
    "review_required": "bold yellow",
    "hold": "bold red",
}

INTERFACE_KIND_STYLE = {
    "physical": "magenta",
    "electrical": "cyan",
    "controls": "bright_blue",
    "logistics": "blue",
    "commissioning": "green",
    "commercial": "dim white",
}

CRITICALITY_STYLE = {
    "high": "red",
    "medium": "yellow",
    "low": "dim white",
}


def render_report(console: Console, report: AnalysisReport) -> None:
    counts = Counter(finding.status.value for finding in report.findings)
    summary_parts = []
    for status, count in sorted(counts.items()):
        style = STATUS_STYLE.get(FindingStatus(status), "white")
        summary_parts.append(f"[{style}]{status}: {count}[/]")
    summary = "  |  ".join(summary_parts)

    console.print()
    console.print(
        Panel(
            Text.assemble(
                ("⚡ RELAYGATE", "bold cyan"),
                ("  ::  ", "dim"),
                (f"PACKAGE: {report.package.external_ref}", "bold white"),
                (f" ({report.package.name})", "dim white"),
                ("  ::  ", "dim"),
                (f"{report.gate.upper()} GATE DECISION: ", "dim"),
                (report.decision.value.upper(), DECISION_STYLE[report.decision.value]),
            ),
            border_style=DECISION_STYLE[report.decision.value].replace("bold ", ""),
            padding=(0, 1),
        )
    )

    model_display = report.model_name or "deterministic baseline"
    console.print(
        f" [dim]Status Summary:[/] {summary}\n"
        f" [dim]Mode:[/] [bold cyan]{report.extraction_mode}[/]  "
        f"[dim]Engine:[/] [bold]{model_display}[/]  "
        f"[dim]Run ID:[/] [dim]{report.id}[/]"
    )
    for note in report.extraction_notes:
        console.print(f" [yellow]⚠ Notice:[/] [dim]{note}[/]")
    console.print()

    table = Table(
        show_header=True,
        header_style="bold cyan",
        border_style="dim",
        expand=True,
        title="[bold]Interface Obligation Matrix[/]",
        title_justify="left",
    )
    table.add_column("ID", style="bold dim", width=9)
    table.add_column("Kind", width=14)
    table.add_column("Obligation / Scope", min_width=26)
    table.add_column("Crit", width=6, justify="center")
    table.add_column("Status", width=16)
    table.add_column("Audit Rationale", min_width=38)

    for finding in report.findings:
        kind = finding.obligation.interface_kind.value
        kind_style = INTERFACE_KIND_STYLE.get(kind, "white")
        crit = finding.obligation.criticality
        crit_style = CRITICALITY_STYLE.get(crit, "white")

        table.add_row(
            finding.id,
            f"[{kind_style}]{kind.upper()}[/]",
            f"[bold white]{finding.obligation.title}[/]\n[dim]{finding.obligation.required_outcome}[/]",
            f"[{crit_style}]{crit.upper()}[/]",
            f"[{STATUS_STYLE[finding.status]}]{finding.status.value.upper()}[/]",
            f"{finding.rationale}\n[dim cyan]{len(finding.evidence)} source claim(s) cited[/]",
        )
    console.print(table)
    console.print(
        "\n [dim]Tip: Run [bold white]relaygate evidence --finding <ID>[/] to view exact quotes, "
        "or [bold white]relaygate clarify --finding <ID> --to <role>[/] to draft a query.[/]\n"
    )


CLAIM_TYPE_STYLE = {
    "requirement": "bold cyan",
    "owner": "bold green",
    "scope_exclusion": "bold red",
    "verification": "bold yellow",
    "asset_alias": "bold magenta",
}


def render_evidence(console: Console, finding: Finding) -> None:
    kind = finding.obligation.interface_kind.value
    kind_style = INTERFACE_KIND_STYLE.get(kind, "white")
    status_style = STATUS_STYLE[finding.status]
    border_color = (
        "red" if "red" in status_style else ("green" if "green" in status_style else "yellow")
    )

    console.print()
    console.print(
        Panel(
            Text.assemble(
                (f"EVIDENCE AUDIT :: {finding.id} ", "bold white"),
                (":: ", "dim"),
                (f"[{kind.upper()}] ", kind_style),
                (finding.obligation.title, "bold cyan"),
                ("  |  STATUS: ", "dim"),
                (finding.status.value.upper(), status_style),
                (f"  |  CONFIDENCE: {finding.confidence:.0%}", "dim white"),
            ),
            border_style=border_color,
            padding=(0, 1),
        )
    )
    console.print(f" [dim]Required Outcome:[/] [white]{finding.obligation.required_outcome}[/]")
    console.print(f" [dim]Finding Rationale:[/] [italic]{finding.rationale}[/]\n")

    if not finding.evidence:
        console.print(" [yellow]⚠ No evidence claims were retained for this finding.[/]\n")
        return

    console.print(f" [bold cyan]Retained Source Evidence ({len(finding.evidence)} claims):[/]")
    for idx, claim in enumerate(finding.evidence, start=1):
        claim_style = CLAIM_TYPE_STYLE.get(claim.claim_type.value, "white")
        console.print(
            Panel(
                Text.assemble(
                    (f"Claim #{idx} [", "dim"),
                    (claim.claim_type.value.upper(), claim_style),
                    ("] ", "dim"),
                    (claim.value, "bold white"),
                    ("\n", "dim"),
                    (
                        f"Citation: {claim.source_span_id}  |  Extractor: {claim.extractor}  |  Confidence: {claim.confidence:.0%}\n",
                        "dim cyan",
                    ),
                    ("Exact Quote: ", "dim white"),
                    (f'"{claim.quote}"', "italic yellow"),
                ),
                border_style="blue",
                padding=(0, 1),
            )
        )
    console.print()


def render_doctor(console: Console, health: OllamaHealth, model: str) -> None:
    if health.reachable:
        installed = model in health.models
        status = "READY" if installed else "RUNTIME READY — MODEL MISSING"
        style = "green" if installed else "yellow"
        detail = model if installed else f"run: ollama pull {model}"
        console.print(
            Panel.fit(f"[{style}]{status}[/]\n{detail}", title="Local LLM", border_style=style)
        )
    else:
        console.print(
            Panel.fit(
                "[yellow]OLLAMA UNAVAILABLE[/]\n"
                "RelayGate remains usable with deterministic extraction.\n"
                f"Reason: {health.reason}",
                title="Local LLM",
                border_style="yellow",
            )
        )


MEMORY_STATUS_STYLE = {
    MemoryStatus.PENDING_REVIEW: "bold yellow",
    MemoryStatus.APPROVED: "bold green",
    MemoryStatus.REJECTED: "bold red",
    MemoryStatus.ARCHIVED: "dim white",
}


def render_memories(console: Console, memories: list[MemoryCard]) -> None:
    if not memories:
        console.print("[dim]No memory cards found.[/]")
        return

    table = Table(
        show_header=True,
        header_style="bold cyan",
        border_style="dim",
        expand=True,
        title="[bold]Mind Memory Knowledge Base[/]",
        title_justify="left",
    )
    table.add_column("ID", style="dim", width=12)
    table.add_column("Scope / Target", width=18)
    table.add_column("Category", width=18)
    table.add_column("Title & Content", min_width=32)
    table.add_column("Status", width=16)
    table.add_column("Attribution", style="dim", min_width=18)

    for card in memories:
        status_style = MEMORY_STATUS_STYLE.get(card.status, "white")
        table.add_row(
            card.id,
            f"[bold white]{card.scope.value.upper()}[/]\n[cyan]{card.scope_target}[/]",
            f"[dim]{card.category.value}[/]",
            f"[bold white]{card.title}[/]\n[dim]{card.content}[/]",
            f"[{status_style}]{card.status.value.upper()}[/]",
            card.source_attribution,
        )
    console.print(table)
    console.print(
        "\n [dim]Use `relaygate memory approve <ID>` to promote a pending memory into active knowledge.[/]\n"
    )


def render_sop_report(console: Console, report: SOPComplianceReport) -> None:
    status_style = {
        "compliant": "bold green",
        "non_compliant": "bold red",
        "review_required": "bold yellow",
    }.get(report.overall_status, "white")

    console.print()
    console.print(
        Panel(
            Text.assemble(
                ("SOP COMPLIANCE AUDIT :: ", "bold cyan"),
                (f"{report.sop_code} ", "bold white"),
                (f"({report.sop_title})", "dim white"),
                ("  ::  PACKAGE: ", "dim"),
                (report.package_ref, "bold white"),
                ("  ::  RESULT: ", "dim"),
                (report.overall_status.upper().replace("_", " "), status_style),
            ),
            border_style=status_style.replace("bold ", ""),
            padding=(0, 1),
        )
    )

    table = Table(
        show_header=True,
        header_style="bold cyan",
        border_style="dim",
        expand=True,
        title="[bold]SOP Checkpoint Verification[/]",
        title_justify="left",
    )
    table.add_column("Checkpoint", width=14)
    table.add_column("Interface", width=14)
    table.add_column("Requirement Criteria", min_width=30)
    table.add_column("Status", width=16)
    table.add_column("Audit Findings / Evidence", min_width=36)

    for item in report.findings:
        chk_status_style = {
            "compliant": "bold green",
            "non_compliant": "bold red",
            "review_required": "bold yellow",
        }.get(item.status, "white")

        evidence_str = ""
        if item.evidence_quotes:
            evidence_str = "\n[italic yellow]\"" + item.evidence_quotes[0][:80] + "...\"[/]"

        table.add_row(
            item.checkpoint.id,
            f"[cyan]{item.checkpoint.interface_kind.value.upper()}[/]",
            item.checkpoint.requirement_summary,
            f"[{chk_status_style}]{item.status.upper().replace('_', ' ')}[/]",
            f"{item.rationale}{evidence_str}",
        )
    console.print(table)
    console.print()


def render_insights(
    console: Console,
    summary: TelemetrySummary,
    vendor_card: VendorRiskScorecard | None = None,
) -> None:
    console.print()
    console.print(
        Panel(
            Text.assemble(
                ("📊 RELAYGATE TELEMETRY & EXECUTION INSIGHTS", "bold cyan"),
            ),
            border_style="cyan",
            padding=(0, 1),
        )
    )

    stats_table = Table(show_header=True, header_style="bold cyan", expand=True)
    stats_table.add_column("Metric Category", style="dim", width=24)
    stats_table.add_column("Value / Distribution", min_width=40)

    stats_table.add_row(
        "Release Gate Runs",
        f"[bold white]{summary.total_runs}[/] runs ([bold red]HOLD: {summary.hold_count}[/], "
        f"[bold green]READY: {summary.ready_count}[/], [bold yellow]REVIEW: {summary.review_required_count}[/])",
    )
    stats_table.add_row(
        "Mind Memory Bank",
        f"[bold white]{summary.total_memories}[/] total cards ([bold green]Approved: {summary.approved_memories}[/], "
        f"[bold yellow]Pending Review: {summary.pending_memories}[/])",
    )

    top_unowned = ", ".join(f"{k} ({c})" for k, c in summary.frequent_unowned_interfaces) or "None recorded"
    stats_table.add_row("Top Scope Bottlenecks", f"[bold red]{top_unowned}[/]")

    console.print(stats_table)

    if vendor_card:
        risk_color = (
            "bold red" if vendor_card.risk_score is not None and vendor_card.risk_score >= 0.6
            else ("bold yellow" if vendor_card.risk_score is not None and vendor_card.risk_score >= 0.3
                  else "bold green")
        )
        risk_label = f"{vendor_card.risk_score:.0%}" if vendor_card.risk_score is not None else "Insufficient data"
        vendor_panel = Panel(
            Text.assemble(
                (f"VENDOR PERFORMANCE INDICATOR: {vendor_card.vendor_name}\n\n", "bold white"),
                ("Observed issue rate: ", "dim"),
                (f"{risk_label}\n", risk_color),
                (f"Evaluations: {vendor_card.total_evaluations}  |  Attributable findings: {vendor_card.observed_findings}  |  Unowned: {vendor_card.unowned_count}  |  Conflicts: {vendor_card.conflict_count}\n", "dim white"),
                (f"Basis: {vendor_card.risk_basis}\n", "dim white"),
                ("Historical Scope Exclusions: ", "dim"),
                (", ".join(vendor_card.top_excluded_interfaces) or "None on record", "bold yellow"),
            ),
            border_style=risk_color.replace("bold ", ""),
            padding=(1, 2),
        )
        console.print(vendor_panel)
    console.print()
