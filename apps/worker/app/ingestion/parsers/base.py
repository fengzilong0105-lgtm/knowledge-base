from __future__ import annotations

from kb_shared.types import ParsedDocument


class BaseParser:
    def parse(self, **kwargs) -> list[ParsedDocument]:
        raise NotImplementedError
