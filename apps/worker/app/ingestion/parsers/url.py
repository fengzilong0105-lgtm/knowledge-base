from __future__ import annotations

import hashlib

import trafilatura
from kb_shared.enums import DocumentType
from kb_shared.types import ParsedDocument


def parse_url(url: str, title: str | None = None) -> ParsedDocument:
    downloaded = trafilatura.fetch_url(url)
    if not downloaded:
        raise ValueError(f"无法抓取 URL: {url}")

    extracted = trafilatura.extract(
        downloaded,
        include_comments=False,
        include_tables=True,
        include_links=False,
    )
    if not extracted:
        raise ValueError(f"URL 未提取到正文: {url}")

    metadata = trafilatura.extract_metadata(downloaded)
    page_title = title or (metadata.title if metadata and metadata.title else url)
    content_hash = hashlib.sha256(extracted.encode("utf-8")).hexdigest()

    doc_metadata = {"url": url}
    if metadata:
        if metadata.author:
            doc_metadata["author"] = metadata.author
        if metadata.date:
            doc_metadata["date"] = metadata.date
        if metadata.sitename:
            doc_metadata["sitename"] = metadata.sitename

    return ParsedDocument(
        title=page_title,
        document_type=DocumentType.HTML.value,
        content=extracted,
        file_path=None,
        content_hash=content_hash,
        metadata=doc_metadata,
    )
