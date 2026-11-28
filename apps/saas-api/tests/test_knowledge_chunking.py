from __future__ import annotations

from saas_api.modules.knowledge.chunking import MAX_TOKENS, chunk_document, estimate_tokens
from saas_api.modules.knowledge.parsing import Heading, PageSpan, ParsedDocument


def document_of(paragraphs: int, *, size: int = 400) -> ParsedDocument:
    text = "\n".join(f"段落{index}:" + "内容" * (size // 2) for index in range(paragraphs))
    return ParsedDocument(text=text, parser="text")


def test_short_document_produces_single_chunk() -> None:
    chunks = chunk_document(document_of(1, size=10))

    assert len(chunks) == 1
    assert chunks[0].content.startswith("段落0")


def test_long_document_splits_with_overlap() -> None:
    chunks = chunk_document(document_of(30, size=800))

    assert len(chunks) > 1
    assert all(estimate_tokens(chunk.content) <= MAX_TOKENS + 120 for chunk in chunks)
    assert chunks[1].char_start < chunks[0].char_end


def test_chunk_metadata_uses_headings_and_pages() -> None:
    text = "# 一级\n" + "内容" * 600 + "\n## 二级\n" + "更多" * 600
    document = ParsedDocument(
        text=text,
        parser="markdown",
        headings=[
            Heading(offset=0, level=1, title="一级"),
            Heading(offset=text.index("## 二级"), level=2, title="二级"),
        ],
        pages=[PageSpan(page_no=1, start=0, end=len(text))],
    )

    chunks = chunk_document(document)

    assert chunks[0].heading_path == "一级"
    assert all(chunk.heading_path for chunk in chunks)
    assert all(chunk.page_no == 1 for chunk in chunks)
    assert chunks[0].char_start >= 0


def test_empty_document_produces_no_chunks() -> None:
    assert chunk_document(ParsedDocument(text="   ", parser="text")) == []
