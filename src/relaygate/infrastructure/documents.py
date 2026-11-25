from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

from relaygate.domain.models import ProjectDocument, SourceSpan


class DocumentReadError(RuntimeError):
    pass


class DocumentReader:
    """Reads locally stored documents while preserving a source locator."""

    def read(self, root: Path, document: ProjectDocument) -> list[SourceSpan]:
        path = root / document.stored_path
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            return self._read_pdf(path, document)
        if suffix in {".txt", ".md", ".json", ".csv"}:
            return self._read_text(path, document)
        raise DocumentReadError(
            f"Unsupported document type {suffix!r} for {document.original_name}"
        )

    @staticmethod
    def _read_text(path: Path, document: ProjectDocument) -> list[SourceSpan]:
        text = path.read_text(encoding="utf-8")
        return [
            SourceSpan(
                id=f"{document.id}:line:{line_number}",
                document_id=document.id,
                document_name=document.original_name,
                locator=f"line {line_number}",
                text=line.strip(),
            )
            for line_number, line in enumerate(text.splitlines(), start=1)
            if line.strip()
        ]

    @staticmethod
    def _read_pdf(path: Path, document: ProjectDocument) -> list[SourceSpan]:
        reader = PdfReader(str(path))
        spans: list[SourceSpan] = []
        for page_number, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            if text.strip():
                spans.append(
                    SourceSpan(
                        id=f"{document.id}:page:{page_number}",
                        document_id=document.id,
                        document_name=document.original_name,
                        locator=f"page {page_number}",
                        text=text.strip(),
                    )
                )
        return spans

    @staticmethod
    def as_json_lines(spans: list[SourceSpan]) -> str:
        return "\n".join(span.model_dump_json() for span in spans)
