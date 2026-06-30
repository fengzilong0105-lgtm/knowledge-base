from __future__ import annotations

import importlib
import logging
from functools import lru_cache

from kb_shared.chunking import chunk_code
from kb_shared.types import TextChunk

logger = logging.getLogger(__name__)

LANGUAGE_BY_EXTENSION: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".java": "java",
    ".go": "go",
    ".rs": "rust",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".c": "cpp",
    ".h": "cpp",
    ".hpp": "cpp",
}

LANGUAGE_PACKAGES: dict[str, str] = {
    "python": "tree_sitter_python",
    "javascript": "tree_sitter_javascript",
    "java": "tree_sitter_java",
    "go": "tree_sitter_go",
    "rust": "tree_sitter_rust",
    "cpp": "tree_sitter_cpp",
}

SYMBOL_NODE_TYPES: dict[str, set[str]] = {
    "python": {"function_definition", "class_definition", "decorated_definition"},
    "javascript": {
        "function_declaration",
        "class_declaration",
        "method_definition",
        "generator_function_declaration",
    },
    "java": {
        "method_declaration",
        "class_declaration",
        "interface_declaration",
        "constructor_declaration",
    },
    "go": {"function_declaration", "method_declaration", "type_declaration"},
    "rust": {"function_item", "impl_item", "struct_item", "enum_item", "trait_item"},
    "cpp": {"function_definition", "class_specifier", "struct_specifier"},
}

NAME_NODE_TYPES = {"identifier", "name", "property_identifier", "type_identifier"}


@lru_cache(maxsize=16)
def _get_parser(language: str):
    package_name = LANGUAGE_PACKAGES.get(language)
    if not package_name:
        return None
    try:
        module = importlib.import_module(package_name)
        from tree_sitter import Language, Parser

        return Parser(Language(module.language()))
    except Exception as exc:
        logger.debug("tree-sitter parser unavailable for %s: %s", language, exc)
        return None


def chunk_code_with_tree_sitter(
    content: str,
    *,
    file_path: str | None,
    chunk_size: int = 1200,
    chunk_overlap: int = 100,
    base_metadata: dict | None = None,
) -> list[TextChunk]:
    if not file_path or not content.strip():
        return []

    suffix = "." + file_path.rsplit(".", 1)[-1].lower() if "." in file_path else ""
    language = LANGUAGE_BY_EXTENSION.get(suffix)
    if not language:
        return []

    parser = _get_parser(language)
    if parser is None:
        return []

    symbol_types = SYMBOL_NODE_TYPES.get(language, set())
    if not symbol_types:
        return []

    try:
        tree = parser.parse(content.encode("utf-8"))
    except Exception as exc:
        logger.debug("tree-sitter parse failed for %s: %s", file_path, exc)
        return []

    base_metadata = dict(base_metadata or {})
    lines = content.splitlines()
    chunks: list[TextChunk] = []

    for node in _iter_symbol_nodes(tree.root_node, symbol_types):
        start_line = node.start_point[0]
        end_line = node.end_point[0]
        symbol_text = "\n".join(lines[start_line : end_line + 1]).strip()
        if len(symbol_text) < 20:
            continue

        symbol_name = _node_name(node) or node.type
        symbol_meta = {
            **base_metadata,
            "chunk_strategy": "tree_sitter",
            "symbol_name": symbol_name,
            "symbol_kind": node.type,
            "line_start": start_line + 1,
            "line_end": end_line + 1,
        }

        if len(symbol_text) <= chunk_size * 1.5:
            chunks.append(TextChunk(content=symbol_text, metadata=symbol_meta))
            continue

        sub_chunks = chunk_code(
            symbol_text,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            base_metadata=symbol_meta,
        )
        chunks.extend(sub_chunks)

    for index, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = index
    return chunks


def _iter_symbol_nodes(node, symbol_types: set[str], parent=None):
    if node.type in symbol_types and (parent is None or parent.type not in symbol_types):
        yield node
    for child in node.children:
        yield from _iter_symbol_nodes(child, symbol_types, node)


def _node_name(node) -> str | None:
    for child in node.children:
        if child.type in NAME_NODE_TYPES:
            return child.text.decode("utf-8", errors="replace")
    for child in node.children:
        name = _node_name(child)
        if name:
            return name
    return None
