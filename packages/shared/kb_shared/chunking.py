import re

from kb_shared.types import TextChunk

_SEPARATOR_RE = re.compile(r"\n{2,}")


def chunk_text(
    text: str,
    *,
    chunk_size: int = 800,
    chunk_overlap: int = 100,
    base_metadata: dict | None = None,
) -> list[TextChunk]:
    """Split plain text into overlapping chunks by paragraph boundaries."""
    text = text.strip()
    if not text:
        return []

    base_metadata = dict(base_metadata or {})
    paragraphs = [p.strip() for p in _SEPARATOR_RE.split(text) if p.strip()]
    if not paragraphs:
        paragraphs = [text]

    raw_chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
        if len(candidate) <= chunk_size:
            current = candidate
            continue
        if current:
            raw_chunks.append(current)
        if len(paragraph) <= chunk_size:
            current = paragraph
        else:
            raw_chunks.extend(_split_long_text(paragraph, chunk_size, chunk_overlap))
            current = ""
    if current:
        raw_chunks.append(current)

    return [
        TextChunk(content=chunk, metadata={**base_metadata, "chunk_index": index})
        for index, chunk in enumerate(raw_chunks)
    ]


def chunk_markdown(
    text: str,
    *,
    chunk_size: int = 800,
    chunk_overlap: int = 100,
    base_metadata: dict | None = None,
) -> list[TextChunk]:
    """Prefer splitting markdown by headings, then fall back to paragraph chunking."""
    text = text.strip()
    if not text:
        return []

    base_metadata = dict(base_metadata or {})
    sections = _split_markdown_sections(text)
    chunks: list[TextChunk] = []
    for section_title, section_body in sections:
        section_meta = {**base_metadata, "section": section_title}
        section_chunks = chunk_text(
            section_body,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            base_metadata=section_meta,
        )
        chunks.extend(section_chunks)

    for index, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = index
    return chunks


def chunk_code(
    content: str,
    *,
    chunk_size: int = 1200,
    chunk_overlap: int = 100,
    base_metadata: dict | None = None,
) -> list[TextChunk]:
    """Split code by line windows while preserving line numbers in metadata."""
    base_metadata = dict(base_metadata or {})
    lines = content.splitlines()
    if not lines:
        return []

    if len(content) <= chunk_size:
        return [
            TextChunk(
                content=content,
                metadata={
                    **base_metadata,
                    "chunk_index": 0,
                    "line_start": 1,
                    "line_end": len(lines),
                },
            )
        ]

    chunks: list[TextChunk] = []
    start = 0
    chunk_index = 0
    while start < len(lines):
        window: list[str] = []
        size = 0
        end = start
        while end < len(lines):
            line = lines[end]
            extra = len(line) + (1 if window else 0)
            if window and size + extra > chunk_size:
                break
            window.append(line)
            size += extra
            end += 1
            if size >= chunk_size:
                break

        if not window:
            window = [lines[start]]
            end = start + 1

        chunks.append(
            TextChunk(
                content="\n".join(window),
                metadata={
                    **base_metadata,
                    "chunk_index": chunk_index,
                    "line_start": start + 1,
                    "line_end": end,
                },
            )
        )
        if end >= len(lines):
            break
        start = max(end - _line_overlap_lines(chunk_overlap, window), start + 1)
        chunk_index += 1
    return chunks


def _split_markdown_sections(text: str) -> list[tuple[str, str]]:
    lines = text.splitlines()
    sections: list[tuple[str, str]] = []
    current_title = ""
    current_lines: list[str] = []

    for line in lines:
        if line.startswith("#"):
            if current_lines:
                sections.append((current_title, "\n".join(current_lines).strip()))
            current_title = line.lstrip("#").strip()
            current_lines = []
        else:
            current_lines.append(line)

    if current_lines:
        sections.append((current_title, "\n".join(current_lines).strip()))

    if not sections:
        return [("", text)]
    return sections


def _split_long_text(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start = max(end - chunk_overlap, start + 1)
    return chunks


def _line_overlap_lines(chunk_overlap: int, window: list[str]) -> int:
    if not window or chunk_overlap <= 0:
        return 0
    total = 0
    count = 0
    for line in reversed(window):
        total += len(line) + 1
        count += 1
        if total >= chunk_overlap:
            break
    return count
