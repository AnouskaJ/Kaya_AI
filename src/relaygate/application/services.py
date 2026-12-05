from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Event, Thread
from time import monotonic

from relaygate.application.memory_service import InsightsService, MemoryService
from relaygate.domain.memory import MemoryCard
from relaygate.domain.models import (
    AnalysisReport,
    EvidenceClaim,
    Finding,
    Obligation,
    SourceSpan,
)
from relaygate.domain.rules import GatePolicy
from relaygate.domain.templates import template_for
from relaygate.infrastructure.cloud_llm import CloudLLMExtractor
from relaygate.infrastructure.documents import DocumentReader
from relaygate.infrastructure.extractors import DeterministicExtractor, relevant_spans
from relaygate.infrastructure.llm_router import SmartModelRouter
from relaygate.infrastructure.ollama import (
    LocalModelError,
    OllamaStructuredExtractor,
    validate_citations,
)
from relaygate.infrastructure.workspace import ProjectWorkspace, WorkspaceError


@dataclass(frozen=True)
class AnalysisOptions:
    gate: str = "release"
    llm_mode: str = "auto"  # off | auto | required
    provider: str = "auto"  # auto | ollama | gemini | groq | deterministic
    model: str | None = None


class RelayGateService:
    def __init__(
        self,
        workspace: ProjectWorkspace,
        *,
        reader: DocumentReader | None = None,
        deterministic_extractor: DeterministicExtractor | None = None,
        local_extractor: OllamaStructuredExtractor | None = None,
        policy: GatePolicy | None = None,
    ) -> None:
        self.workspace = workspace
        self.reader = reader or DocumentReader()
        self.deterministic_extractor = deterministic_extractor or DeterministicExtractor()
        self.local_extractor = local_extractor or OllamaStructuredExtractor()
        self.policy = policy or GatePolicy()

    def analyze(
        self,
        package_ref: str,
        options: AnalysisOptions,
        *,
        progress_callback: Callable[[str], None] | None = None,
    ) -> AnalysisReport:
        if options.llm_mode not in {"off", "auto", "required"}:
            raise WorkspaceError("--llm-mode must be one of off, auto, required.")
        state = self.workspace.load_state()
        package = self.workspace.find_package(package_ref)
        obligations = list(template_for(package.equipment_type))
        active_memories = MemoryService(self.workspace).query_active_memories(
            package_ref=package.external_ref
        )

        if progress_callback:
            progress_callback(f"indexing {len(state.documents)} project documents...")

        spans = [
            span
            for document in state.documents
            for span in self.reader.read(self.workspace.root, document)
        ]
        self.workspace.persist_source_spans(spans)

        if progress_callback:
            progress_callback(
                f"read {len(state.documents)} project documents into {len(spans)} source spans "
                "with source locations."
            )
            progress_callback(f"running baseline extraction across {len(spans)} source spans...")

        claims = self.deterministic_extractor.extract(spans, obligations)
        if progress_callback:
            progress_callback(
                f"deterministic pass identified {len(claims)} explicit requirement claim(s); "
                "checking what still needs model review."
            )
        extraction_mode = "deterministic"
        model_name: str | None = None
        extraction_notes: list[str] = []

        if options.llm_mode != "off":
            router = SmartModelRouter(ollama_extractor=self.local_extractor)
            selection = router.select(
                llm_mode=options.llm_mode,
                provider=options.provider,
                model=options.model,
                spans=spans,
                deterministic_claims=claims,
            )
            extraction_notes.append(selection.reason)

            if selection.extractor is None:
                # Auto router determined deterministic markers cover all spans
                pass
            else:
                health = selection.extractor.health()
                if health.reachable and (
                    selection.provider != "ollama" or selection.extractor.model in health.models
                ):
                    if progress_callback:
                        progress_callback(
                            f"{selection.provider} model {selection.extractor.model} ready; "
                            f"{selection.reason}"
                        )
                    local_claims, rejected_count, failed_groups = self._extract_local_claims(
                        spans,
                        obligations,
                        options.llm_mode,
                        extractor=selection.extractor,
                        memory_context=active_memories,
                        progress_callback=progress_callback,
                    )
                    claims.extend(local_claims)
                    extraction_mode = (
                        "deterministic+local_llm"
                        if selection.provider == "ollama"
                        else f"deterministic+{selection.provider}"
                    )
                    model_name = selection.extractor.model
                    if rejected_count:
                        extraction_notes.append(
                            f"{rejected_count} model claim(s) were discarded by citation, relevance, "
                            "confidence, or claim-type validation."
                        )
                    if failed_groups:
                        extraction_notes.append(
                            "LLM could not complete extraction for: "
                            + ", ".join(failed_groups)
                            + "."
                        )
                elif options.llm_mode == "required":
                    reason = (
                        health.reason or f"model {selection.extractor.model!r} is not installed"
                    )
                    raise WorkspaceError(f"LLM was required but unavailable: {reason}")
                else:
                    reason = (
                        health.reason or f"model {selection.extractor.model!r} is not installed"
                    )
                    extraction_notes.append(f"LLM skipped: {reason}")

        if active_memories:
            extraction_notes.append(
                f"{len(active_memories)} approved Mind Memory card(s) active for institutional context."
            )

        if progress_callback:
            progress_callback(
                f"evaluating deterministic gate policy across {len(obligations)} obligations; "
                "checking requirements, ownership, and verification evidence..."
            )

        findings = [
            self.policy.evaluate(obligation, claims, index)
            for index, obligation in enumerate(obligations, start=1)
        ]
        report = AnalysisReport(
            package=package,
            gate=options.gate,
            decision=self.policy.decision(findings),
            model_name=model_name,
            extraction_mode=extraction_mode,
            extraction_notes=extraction_notes,
            findings=findings,
        )
        self.workspace.write_run(report.id, report.model_dump(mode="json"))
        InsightsService(self.workspace).record_run(report)
        if progress_callback:
            progress_callback(
                f"saved {report.decision.value.upper()} decision with "
                f"{len(findings)} evidence-linked obligation findings."
            )
        return report

    def _extract_local_claims(
        self,
        spans: list[SourceSpan],
        obligations: list[Obligation],
        llm_mode: str,
        *,
        extractor: OllamaStructuredExtractor | None = None,
        memory_context: list[MemoryCard] | None = None,
        progress_callback: Callable[[str], None] | None = None,
    ) -> tuple[list[EvidenceClaim], int, list[str]]:
        """Use small, interface-focused prompts rather than one huge request.

        A 4B local model is reliable at extracting a few adjacent obligations,
        but a request containing every construction interface tends to be slow
        and to confuse labels. The deterministic gate still joins the results
        across all document families.
        """
        active_extractor = extractor or self.local_extractor
        grouped: dict[str, list[Obligation]] = defaultdict(list)
        for obligation in obligations:
            grouped[obligation.interface_kind.value].append(obligation)

        work_items: list[tuple[str, list[Obligation], list[SourceSpan]]] = []
        for interface_kind, group in grouped.items():
            if progress_callback:
                progress_callback(
                    f"screening source spans for {interface_kind} obligations against "
                    "their package-specific keywords..."
                )
            candidates = relevant_spans(spans, group)
            if candidates:
                work_items.append((interface_kind, group, candidates))
            elif progress_callback:
                progress_callback(
                    f"no source spans matched {interface_kind} obligations; "
                    "skipping the model call for this category."
                )

        def _run_group(
            item: tuple[str, list[Obligation], list[SourceSpan]],
        ) -> tuple[
            str,
            list[Obligation],
            list[SourceSpan],
            list[EvidenceClaim] | None,
            LocalModelError | None,
        ]:
            kind, grp, cands = item
            if progress_callback:
                progress_callback(
                    f"selected {len(cands)} source spans for {kind}; "
                    f"requesting structured claims from {active_extractor.model}..."
                )
            started = monotonic()
            stop_heartbeat = Event()
            heartbeat: Thread | None = None
            if progress_callback and isinstance(active_extractor, OllamaStructuredExtractor):

                def report_wait() -> None:
                    while not stop_heartbeat.wait(3.0):
                        elapsed = int(monotonic() - started)
                        progress_callback(
                            f"local inference running for {elapsed}s on {kind}; "
                            "extracting exact-quote claims from local source passages..."
                        )

                heartbeat = Thread(target=report_wait, name="relaygate-llm-progress", daemon=True)
                heartbeat.start()
            try:
                relevant_memory = [
                    card
                    for card in (memory_context or [])
                    if any(
                        keyword.casefold() in f"{card.title} {card.content}".casefold()
                        for obligation in grp
                        for keyword in obligation.keywords
                    )
                ][:5]
                if relevant_memory and progress_callback:
                    progress_callback(
                        f"retrieved {len(relevant_memory)} approved memory card(s) "
                        f"relevant to {kind}; using them as search context, not as evidence..."
                    )
                drafts = active_extractor.extract(cands, grp, memory_context=relevant_memory)
                if progress_callback:
                    progress_callback(
                        f"received {len(drafts)} {kind} claim draft(s) in "
                        f"{int(monotonic() - started)}s; checking each quote against its "
                        "original source span..."
                    )
                return kind, grp, cands, drafts, None
            except LocalModelError as error:
                return kind, grp, cands, None, error
            finally:
                stop_heartbeat.set()
                if heartbeat:
                    heartbeat.join(timeout=0.2)

        if isinstance(active_extractor, CloudLLMExtractor) and len(work_items) > 1:
            with ThreadPoolExecutor(max_workers=min(6, len(work_items))) as pool:
                results = list(pool.map(_run_group, work_items))
        else:
            results = [_run_group(item) for item in work_items]

        accepted: list[EvidenceClaim] = []
        rejected_count = 0
        failed_groups: list[str] = []
        for interface_kind, group, candidates, drafts, error in results:
            if error is not None:
                if llm_mode == "required":
                    raise WorkspaceError(
                        f"LLM extraction failed for {interface_kind}: {error}"
                    ) from error
                failed_groups.append(interface_kind)
                continue
            validation = validate_citations(drafts or [], candidates, group)
            accepted.extend(validation.accepted)
            rejected_count += validation.rejected_count
            if progress_callback:
                progress_callback(
                    f"validated {len(validation.accepted)} {interface_kind} claim(s) "
                    f"({validation.rejected_count} rejected)"
                )
        return accepted, rejected_count, failed_groups

    def latest_report(self, package_ref: str) -> AnalysisReport:
        package = self.workspace.find_package(package_ref)
        for payload in self.workspace.analysis_run_payloads():
            report = AnalysisReport.model_validate(payload)
            if report.package.id == package.id:
                return report
        raise WorkspaceError(f"No analysis run exists for package {package.external_ref!r}.")

    def finding(self, finding_id: str) -> tuple[AnalysisReport, Finding]:
        for payload in self.workspace.analysis_run_payloads():
            report = AnalysisReport.model_validate(payload)
            for finding in report.findings:
                if finding.id == finding_id:
                    return report, finding
        raise WorkspaceError(f"No finding with ID {finding_id!r} exists.")

    def clarification_draft(self, finding_id: str, recipient_role: str) -> str:
        report, finding = self.finding(finding_id)
        citations = (
            "\n".join(f"- {claim.source_span_id}: {claim.quote}" for claim in finding.evidence)
            or "- No source claim was retained."
        )
        return (
            f"Subject: Clarification requested - {report.package.external_ref} / {finding.obligation.title}\n\n"
            f"Please confirm accountability and verification coverage for: "
            f"{finding.obligation.required_outcome}\n\n"
            f"RelayGate identified this as {finding.status.value}. It does not assign contractual "
            f"responsibility; it requests the project team's written clarification.\n\n"
            f"Evidence reviewed:\n{citations}\n\n"
            f"Requested recipient role: {recipient_role}\n"
            "Requested response: identify the accountable party, governing scope record, "
            "and planned verification or acceptance step.\n"
        )
