from __future__ import annotations

import math
from dataclasses import dataclass

from .parsing import ParsedDocument

TARGET_TOKENS = 500
MIN_TOKENS = 400
MAX_TOKENS = 600
OVERLAP_TOKENS = 80


@dataclass(frozen=True)
class ChunkData:
    content: str
    heading_path: str | None
    page_no: int | None
    char_start: int
    char_end: int


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


def chunk_document(document: ParsedDocument) -> list[ChunkData]:
    text = document.text
    if not text.strip():
        return []

    spans = _split_spans(text)
    raw: list[tuple[int, int]] = []
    current_start: int | None = None
    current_end = 0
    for start, end in spans:
        if current_start is None:
            current_start, current_end = start, end
            continue
        if estimate_tokens(text[current_start:end]) <= MAX_TOKENS:
            current_end = end
        else:
            raw.append((current_start, current_end))
            current_start, current_end = start, end
        if estimate_tokens(text[current_start:current_end]) >= TARGET_TOKENS:
            raw.append((current_start, current_end))
            current_start = None
    if current_start is not None:
        raw.append((current_start, current_end))

    chunks: list[ChunkData] = []
    previous_end: int | None = None
    for start, end in raw:
        chunk_start = start if previous_end is None else max(0, start - OVERLAP_TOKENS * 4)
        chunks.append(_make_chunk(document, chunk_start, end))
        previous_end = end
    return [chunk for chunk in chunks if chunk.content.strip()]


def _split_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    cursor = 0
    for line in text.splitlines(keepends=True):
        end = cursor + len(line)
        if line.strip():
            spans.append((cursor, end))
        cursor = end
    if not spans:
        return [(0, len(text))]
    # 超长段落按最大窗口切开
    expanded: list[tuple[int, int]] = []
    max_chars = MAX_TOKENS * 4
    for start, end in spans:
        while end - start > max_chars:
            expanded.append((start, start + max_chars))
            start += max_chars
        expanded.append((start, end))
    return expanded


def _too_small(gap: int) -> bool:
    return gap <= OVERLAP_TOKENS * 4


def _make_chunk(document: ParsedDocument, start: int, end: int) -> ChunkData:
    content = document.text[start:end].strip()
    return ChunkData(
        content=content,
        heading_path=_heading_path(document, start),
        page_no=_page_no(document, start),
        char_start=start,
        char_end=end,
    )


def _heading_path(document: ParsedDocument, offset: int) -> str | None:
    stack: list[tuple[int, str]] = []
    for heading in document.headings:
        if heading.offset > offset:
            break
        while stack and stack[-1][0] >= heading.level:
            stack.pop()
        stack.append((heading.level, heading.title))
    if not stack:
        return None
    return " > ".join(title for _, title in stack)


def _page_no(document: ParsedDocument, offset: int) -> int | None:
    for page in document.pages:
        if page.start <= offset < page.end:
            return page.page_no
    return None
