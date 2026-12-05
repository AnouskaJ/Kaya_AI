"""Persistent, human-readable progress for CLI analysis runs."""

from __future__ import annotations

import re
from threading import RLock

from rich.console import Console, Group, RenderableType
from rich.live import Live
from rich.panel import Panel
from rich.text import Text


class AnalysisProgress:
    """Keep finished analysis stages visible while one live status can change."""

    _HEARTBEAT = re.compile(r"local inference running for (\d+)s on ([\w-]+)", re.IGNORECASE)

    def __init__(self, console: Console) -> None:
        self.console = console
        self._lock = RLock()
        self._steps: dict[str, tuple[str, str, str]] = {}
        self._active_interface: str | None = None
        self._activity = "Preparing the package review and evidence pipeline."
        self._live = Live(
            self._render(),
            console=console,
            refresh_per_second=4,
            transient=False,
            vertical_overflow="visible",
        )

    def __enter__(self) -> AnalysisProgress:
        self._live.start()
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self._live.stop()

    def __call__(self, message: str) -> None:
        with self._lock:
            self._consume(message)
            self._live.update(self._render(), refresh=True)

    def _set_step(self, key: str, label: str, detail: str, state: str = "done") -> None:
        self._steps[key] = (label, detail, state)

    def _append_step(self, key: str, detail: str, state: str | None = None) -> None:
        prior = self._steps.get(key)
        if prior:
            self._steps[key] = (prior[0], f"{prior[1]} → {detail}", state or prior[2])

    def _consume(self, message: str) -> None:
        lower = message.casefold()

        if lower.startswith("indexing "):
            count = re.search(r"indexing (\d+) project documents", lower)
            documents = count.group(1) if count else "the"
            self._set_step(
                "workspace",
                "Workspace and memory loaded",
                f"Checking the package record, {documents} project documents, and approved project memory.",
            )
            self._activity = "Reading and normalizing project records into citable source spans."
            return

        if lower.startswith("read ") and "source spans" in lower:
            match = re.search(r"read (\d+) project documents into (\d+) source spans", lower)
            if match:
                self._set_step(
                    "source_read",
                    "Source documents normalized",
                    f"Read {match.group(1)} documents into {match.group(2)} located source spans.",
                )
            self._activity = "Building the deterministic evidence baseline before model review."
            return

        if lower.startswith("running baseline extraction"):
            return

        if lower.startswith("deterministic pass identified"):
            self._set_step(
                "baseline",
                "Deterministic evidence baseline built",
                message.rstrip("."),
            )
            self._activity = "Routing only relevant evidence spans to the configured model."
            return

        if "model" in lower and "ready" in lower:
            provider = lower.split(" model ", 1)[0]
            is_local = provider == "ollama"
            detail = f"{message}. "
            if is_local:
                detail += "Source evidence stays in this workspace; model claims still require citation checks."
            else:
                detail += (
                    f"Relevant source passages are sent to {provider} for extraction; "
                    "RelayGate still validates citations locally."
                )
            self._set_step(
                "model",
                "Local model selected" if is_local else "Cloud model selected",
                detail,
            )
            self._activity = "Preparing category-specific prompts and approved memory context."
            return

        if lower.startswith("screening source spans for "):
            match = re.search(
                r"screening source spans for ([\w-]+) obligations", message, re.IGNORECASE
            )
            if not match:
                return
            kind = match.group(1)
            self._active_interface = kind.casefold()
            self._set_step(
                f"interface:{self._active_interface}",
                f"{kind.title()} evidence flow",
                "Matched obligation keywords to relevant project passages.",
                "active",
            )
            self._activity = f"Searching project text for evidence related to {kind} obligations."
            return

        if lower.startswith("no source spans matched "):
            match = re.search(
                r"no source spans matched ([\w-]+) obligations", message, re.IGNORECASE
            )
            if match:
                kind = match.group(1)
                self._set_step(
                    f"interface:{kind.casefold()}",
                    f"{kind.title()} evidence flow",
                    "No relevant passage was found, so no model call was made for this category.",
                    "warning",
                )
            self._activity = "Continuing to the next evidence category."
            return

        if lower.startswith("selected ") and "requesting structured claims" in lower:
            match = re.search(
                r"selected (\d+) source spans for ([\w-]+).*from (.+)\.\.\.", message, re.IGNORECASE
            )
            if match:
                count, kind, model = match.groups()
                self._active_interface = kind.casefold()
                self._append_step(
                    f"interface:{self._active_interface}",
                    f"selected {count} spans; asking {model} for exact-quote requirement, owner, and verification claims.",
                    "active",
                )
                self._activity = f"Waiting for {model} to extract structured {kind} claims."
            return

        if lower.startswith("retrieved ") and "memory card" in lower:
            if self._active_interface:
                prior = self._steps.get(f"interface:{self._active_interface}")
                if prior:
                    self._append_step(
                        f"interface:{self._active_interface}",
                        "added approved memory as context only, never as evidence.",
                        "active",
                    )
            self._activity = "Using approved project memory to focus the search, while keeping it separate from evidence."
            return

        heartbeat = self._HEARTBEAT.search(message)
        if heartbeat:
            elapsed, kind = heartbeat.groups()
            self._active_interface = kind.casefold()
            self._activity = (
                f"Ollama is processing {kind} evidence locally ({elapsed}s elapsed); "
                "waiting for its structured claims before citation validation."
            )
            return

        if lower.startswith("received ") and "claim draft" in lower:
            match = re.search(
                r"received (\d+) ([\w-]+) claim draft\(s\) in (\d+)s", message, re.IGNORECASE
            )
            if match:
                count, kind, seconds = match.groups()
                key = f"interface:{kind.casefold()}"
                self._append_step(
                    key,
                    f"model returned {count} draft claim(s) in {seconds}s; checking exact citations.",
                    "active",
                )
            self._activity = (
                message.rstrip(".") + ". Checking each quote against its original source span."
            )
            return

        if lower.startswith("validated "):
            match = re.search(
                r"validated (\d+) ([\w-]+) claim\(s\) \((\d+) rejected\)", message, re.IGNORECASE
            )
            if match:
                accepted, kind, rejected = match.groups()
                self._active_interface = kind.casefold()
                self._append_step(
                    f"interface:{self._active_interface}",
                    f"accepted {accepted}, rejected {rejected} unsupported claim(s).",
                    "done" if rejected == "0" else "warning",
                )
                self._activity = "Moving to the next evidence category."
            return

        if lower.startswith("evaluating deterministic gate policy"):
            self._set_step(
                "gate",
                "Gate rules evaluated",
                "Checking every obligation for a stated requirement, accountable owner, and verification evidence.",
                "active",
            )
            self._activity = "Applying deterministic release rules to validated evidence only."
            return

        if lower.startswith("saved ") and "decision" in lower:
            self._set_step(
                "gate",
                "Gate decision recorded",
                f"{message.rstrip('.')} Report and audit evidence are saved to the local workspace.",
            )
            self._activity = "Analysis complete. Rendering the final evidence-backed report."

    def _render(self) -> RenderableType:
        heading = Text("RelayGate is thinking", style="bold cyan")
        heading.append("  ·  execution steps stay visible", style="dim")
        rows: list[Text] = [heading]
        for number, (label, detail, state) in enumerate(self._steps.values(), start=1):
            symbol, color = {
                "done": ("✓", "green"),
                "active": ("●", "cyan"),
                "warning": ("!", "yellow"),
            }[state]
            line = Text(f"{number:02d} {symbol} {label}: ", style=f"bold {color}")
            line.append(detail, style="white")
            rows.append(line)
        current = Text("…  ", style="bold cyan")
        current.append(self._activity, style="bright_cyan")
        rows.append(current)
        return Panel(Group(*rows), border_style="cyan", padding=(0, 1))
