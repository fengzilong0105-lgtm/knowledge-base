from dataclasses import dataclass, field


@dataclass
class ParsedDocument:
    title: str
    document_type: str
    content: str
    file_path: str | None = None
    content_hash: str | None = None
    metadata: dict = field(default_factory=dict)


@dataclass
class TextChunk:
    content: str
    metadata: dict = field(default_factory=dict)
