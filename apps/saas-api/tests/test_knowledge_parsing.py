from __future__ import annotations

import io
import zipfile

import pytest
from docx import Document
from reportlab.pdfgen import canvas

from saas_api.modules.knowledge.parsing import (
    IngestError,
    detect_type,
    parse_document,
    parse_sync,
    validate_file,
)


def make_pdf(text: str) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(72, 720, text)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def make_docx(text: str, *, heading: str | None = None) -> bytes:
    document = Document()
    if heading:
        document.add_heading(heading, level=1)
    document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("filename", "data", "kind"),
    [
        ("a.pdf", make_pdf("order query"), "pdf"),
        ("a.docx", make_docx("订单查询"), "docx"),
        ("a.md", "# 标题\n内容".encode(), "markdown"),
        ("a.txt", "纯文本内容".encode(), "text"),
        ("a.html", b"<!doctype html><html><body>hi</body></html>", "html"),
    ],
)
def test_detect_and_validate_supported_types(
    filename: str, data: bytes, kind: str
) -> None:
    assert detect_type(data, filename) == kind
    assert validate_file(data, filename, max_bytes=10 * 1024 * 1024) == kind


def test_fake_extension_is_rejected() -> None:
    with pytest.raises(IngestError):
        validate_file(b"just text", "doc.pdf", max_bytes=1024)


def test_unsupported_extension_is_rejected() -> None:
    with pytest.raises(IngestError):
        validate_file(b"MZ binary", "tool.exe", max_bytes=1024)


def test_oversized_file_is_rejected() -> None:
    with pytest.raises(IngestError):
        validate_file(b"x" * 200, "a.txt", max_bytes=100)


def test_archive_entry_limit() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        for index in range(120):
            archive.writestr(f"part{index}.xml", "x")
    with pytest.raises(IngestError):
        validate_file(buffer.getvalue(), "a.docx", max_bytes=10 * 1024 * 1024)


def test_parse_extracts_text_per_format() -> None:
    assert "order query" in parse_sync("pdf", make_pdf("order query")).text
    assert "订单查询" in parse_sync("docx", make_docx("订单查询")).text
    assert "订单查询" in parse_sync("markdown", "# 标题\n订单查询".encode()).text
    assert "订单查询" in parse_sync("text", "订单查询".encode()).text
    assert "订单查询" in parse_sync(
        "html", "<html><body><p>订单查询</p></body></html>".encode()
    ).text


def test_markdown_and_html_record_headings() -> None:
    markdown = parse_sync("markdown", "# 一级\n正文\n## 二级\n更多".encode())
    assert [(h.level, h.title) for h in markdown.headings] == [(1, "一级"), (2, "二级")]

    html = parse_sync("html", b"<html><body><h2>FAQ</h2><p>x</p></body></html>")
    assert html.headings and html.headings[0].title == "FAQ"


def test_isolated_parser_times_out_on_zero_budget() -> None:
    with pytest.raises(IngestError) as exc:
        parse_document(
            make_pdf("x"), "a.pdf", timeout_seconds=0, isolated=True
        )
    assert exc.value.code == "parse_timeout"
