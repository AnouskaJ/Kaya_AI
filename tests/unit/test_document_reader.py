from pathlib import Path

import pytest
from pypdf import PdfWriter

from relaygate.domain.models import DocumentKind, ProjectDocument
from relaygate.infrastructure.documents import DocumentReader, DocumentReadError


def test_read_text_lines(tmp_path: Path):
    file_path = tmp_path / "spec.txt"
    file_path.write_text("Line 1 requirement\n\nLine 3 owner\n", encoding="utf-8")
    doc = ProjectDocument(
        kind=DocumentKind.SPECIFICATION,
        original_name="spec.txt",
        stored_path="spec.txt",
        content_sha256="abc",
    )
    reader = DocumentReader()
    spans = reader.read(tmp_path, doc)
    assert len(spans) == 2
    assert spans[0].locator == "line 1"
    assert spans[0].text == "Line 1 requirement"
    assert spans[1].locator == "line 3"
    assert spans[1].text == "Line 3 owner"


def test_unsupported_document_type(tmp_path: Path):
    file_path = tmp_path / "drawing.dwg"
    file_path.write_bytes(b"dummy")
    doc = ProjectDocument(
        kind=DocumentKind.SPECIFICATION,
        original_name="drawing.dwg",
        stored_path="drawing.dwg",
        content_sha256="abc",
    )
    reader = DocumentReader()
    with pytest.raises(DocumentReadError):
        reader.read(tmp_path, doc)


def test_read_pdf_pages(tmp_path: Path):
    # Generate minimal valid PDF using pypdf
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    pdf_path = tmp_path / "sample.pdf"
    with pdf_path.open("wb") as f:
        writer.write(f)

    doc = ProjectDocument(
        kind=DocumentKind.SPECIFICATION,
        original_name="sample.pdf",
        stored_path="sample.pdf",
        content_sha256="abc",
    )
    reader = DocumentReader()
    spans = reader.read(tmp_path, doc)
    # Blank page returns no text, so spans is empty
    assert isinstance(spans, list)
