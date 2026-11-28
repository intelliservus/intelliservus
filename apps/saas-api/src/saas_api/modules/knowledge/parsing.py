from __future__ import annotations

import io
import multiprocessing
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import cast

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".md", ".markdown", ".txt", ".html", ".htm"}
MAX_ARCHIVE_FILES = 100
MAX_ARCHIVE_UNCOMPRESSED = 200 * 1024 * 1024
MAX_ARCHIVE_RATIO = 20
MEMORY_LIMIT_BYTES = 512 * 1024 * 1024


class IngestError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class PageSpan:
    page_no: int
    start: int
    end: int


@dataclass(frozen=True)
class Heading:
    offset: int
    level: int
    title: str


@dataclass(frozen=True)
class ParsedDocument:
    text: str
    parser: str
    pages: list[PageSpan] = field(default_factory=list)
    headings: list[Heading] = field(default_factory=list)


def detect_type(data: bytes, filename: str) -> str:
    """魔数优先、扩展名只作提示；扩展名与内容不符时拒绝。"""
    extension = _extension(filename)
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if "[Content_Types].xml" in archive.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            pass

    head = data[:512].lstrip().lower()
    if head.startswith(b"<!doctype html") or head.startswith(b"<html"):
        return "html"

    if extension in {".md", ".markdown"}:
        return "markdown"
    if extension in {".html", ".htm"}:
        return "html"
    if extension == ".txt":
        return "text"
    if extension in {".pdf", ".docx"}:
        raise IngestError("unsupported_type", "file content does not match extension")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise IngestError("unsupported_type", "unsupported file type") from exc
    return "text"


def validate_file(data: bytes, filename: str, *, max_bytes: int) -> str:
    if not data:
        raise IngestError("empty_file", "file is empty")
    if len(data) > max_bytes:
        raise IngestError("file_too_large", "file exceeds size limit")
    extension = _extension(filename)
    if extension not in SUPPORTED_EXTENSIONS:
        raise IngestError("unsupported_type", f"extension {extension} is not allowed")
    kind = detect_type(data, filename)
    if kind == "docx":
        _validate_archive(data)
    return kind


def parse_document(
    data: bytes, filename: str, *, timeout_seconds: int, isolated: bool = True
) -> ParsedDocument:
    kind = detect_type(data, filename)
    if not isolated:
        return parse_sync(kind, data)

    context = multiprocessing.get_context("spawn")
    parent, child = context.Pipe(duplex=False)
    process = context.Process(target=_parse_child, args=(kind, data, child))
    process.start()
    child.close()
    try:
        if not parent.poll(timeout_seconds):
            process.terminate()
            process.join(5)
            raise IngestError("parse_timeout", "parsing exceeded time limit")
        status, payload = parent.recv()
    except EOFError as exc:
        raise IngestError("parse_failed", "parser process crashed") from exc
    finally:
        parent.close()
        process.join(5)
    if status == "error":
        raise IngestError("parse_failed", str(payload))
    return cast(ParsedDocument, payload)


def parse_sync(kind: str, data: bytes) -> ParsedDocument:
    if kind == "pdf":
        return _parse_pdf(data)
    if kind == "docx":
        return _parse_docx(data)
    if kind == "html":
        return _parse_html(data)
    if kind == "markdown":
        return _parse_markdown(data)
    return ParsedDocument(text=data.decode("utf-8", errors="replace"), parser="text")


def _parse_child(kind: str, data: bytes, connection: object) -> None:  # pragma: no cover
    try:
        _limit_memory()
        connection.send(("ok", parse_sync(kind, data)))  # type: ignore[attr-defined]
    except Exception as exc:  # noqa: BLE001 - 子进程统一回传错误
        connection.send(("error", f"{type(exc).__name__}: {exc}"))  # type: ignore[attr-defined]
    finally:
        connection.close()  # type: ignore[attr-defined]


def _limit_memory() -> None:  # pragma: no cover - 平台相关
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))
    except (ImportError, ValueError, OSError):
        pass


def _parse_pdf(data: bytes) -> ParsedDocument:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    parts: list[str] = []
    pages: list[PageSpan] = []
    cursor = 0
    for index, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if parts:
            parts.append("\n")
            cursor += 1
        start = cursor
        parts.append(text)
        cursor += len(text)
        pages.append(PageSpan(page_no=index, start=start, end=cursor))
    return ParsedDocument(text="".join(parts), parser="pypdf", pages=pages)


def _parse_docx(data: bytes) -> ParsedDocument:
    from docx import Document

    document = Document(io.BytesIO(data))
    parts: list[str] = []
    headings: list[Heading] = []
    cursor = 0
    for paragraph in document.paragraphs:
        text = paragraph.text
        style = (paragraph.style.name if paragraph.style is not None else "") or ""
        if style.lower().startswith("heading"):
            level = _heading_level(style)
            headings.append(Heading(offset=cursor, level=level, title=text.strip()))
        parts.append(text)
        cursor += len(text) + 1
    return ParsedDocument(text="\n".join(parts), parser="docx", headings=headings)


class _HtmlTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.headings: list[Heading] = []
        self._heading_level = 0
        self._heading_text: list[str] = []
        self._length = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {f"h{level}" for level in range(1, 7)}:
            self._heading_level = int(tag[1])
            self._heading_text = []
        if tag in {"p", "br", "div", "li", "tr"}:
            self.parts.append("\n")
            self._length += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.startswith("h") and tag[1:].isdigit():
            title = "".join(self._heading_text).strip()
            if title:
                self.headings.append(
                    Heading(offset=self._length, level=self._heading_level, title=title)
                )
            self._heading_level = 0
            self._heading_text = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)
        self._length += len(data)
        if self._heading_level:
            self._heading_text.append(data)


def _parse_html(data: bytes) -> ParsedDocument:
    extractor = _HtmlTextExtractor()
    extractor.feed(data.decode("utf-8", errors="replace"))
    extractor.close()
    text = "".join(extractor.parts)
    return ParsedDocument(text=text, parser="html", headings=extractor.headings)


def _parse_markdown(data: bytes) -> ParsedDocument:
    text = data.decode("utf-8", errors="replace")
    headings: list[Heading] = []
    cursor = 0
    for line in text.splitlines(keepends=True):
        stripped = line.lstrip()
        if stripped.startswith("#"):
            level = len(stripped) - len(stripped.lstrip("#"))
            title = stripped[level:].strip()
            if title:
                headings.append(Heading(offset=cursor, level=min(level, 6), title=title))
        cursor += len(line)
    return ParsedDocument(text=text, parser="markdown", headings=headings)


def _validate_archive(data: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_ARCHIVE_FILES:
                raise IngestError("archive_too_many_files", "archive has too many entries")
            total = sum(info.file_size for info in infos)
            if total > MAX_ARCHIVE_UNCOMPRESSED:
                raise IngestError("archive_too_large", "archive expands beyond limit")
            if (
                total > 10 * 1024 * 1024
                and len(data)
                and total / len(data) > MAX_ARCHIVE_RATIO
            ):
                raise IngestError("archive_ratio", "archive compression ratio is suspicious")
            if any(info.filename.count("/") > 2 for info in infos):
                raise IngestError("archive_nested", "archive nesting is too deep")
    except zipfile.BadZipFile as exc:
        raise IngestError("unsupported_type", "invalid docx archive") from exc


def _heading_level(style: str) -> int:
    digits = "".join(char for char in style if char.isdigit())
    return min(int(digits), 6) if digits else 1


def _extension(filename: str) -> str:
    lowered = filename.lower()
    dot = lowered.rfind(".")
    return "" if dot < 0 else lowered[dot:]
