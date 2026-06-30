from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from kb_shared.runtime_config import get_effective_vision_config
from kb_shared.vision_config import VisionConfig

logger = logging.getLogger(__name__)


@dataclass
class OcrResult:
    text: str
    provider: str
    line_count: int
    confidence: float | None = None
    error: str | None = None


class OcrService:
    def __init__(self, config: VisionConfig | None = None) -> None:
        self.config = config or get_effective_vision_config()

    def extract_text(self, image_path: Path) -> OcrResult:
        provider = self.config.ocr_provider
        if provider == "none":
            return OcrResult(text="", provider="none", line_count=0)

        if provider == "paddleocr":
            result = self._extract_with_paddleocr(image_path)
            if result.text or not result.error:
                return result
            logger.warning("PaddleOCR failed, falling back to Tesseract: %s", result.error)
            return self._extract_with_tesseract(image_path)

        return self._extract_with_tesseract(image_path)

    def _extract_with_paddleocr(self, image_path: Path) -> OcrResult:
        try:
            from paddleocr import PaddleOCR
        except ImportError as exc:
            return OcrResult(
                text="",
                provider="paddleocr",
                line_count=0,
                error=f"PaddleOCR not installed: {exc}",
            )

        try:
            ocr = PaddleOCR(use_angle_cls=True, lang=self._paddle_lang(), show_log=False)
            raw = ocr.ocr(str(image_path), cls=True)
        except Exception as exc:
            return OcrResult(
                text="",
                provider="paddleocr",
                line_count=0,
                error=str(exc),
            )

        lines: list[str] = []
        scores: list[float] = []
        for block in raw or []:
            for item in block or []:
                if not item or len(item) < 2:
                    continue
                text_info = item[1]
                if not text_info:
                    continue
                text = str(text_info[0]).strip()
                if text:
                    lines.append(text)
                if len(text_info) > 1 and text_info[1] is not None:
                    scores.append(float(text_info[1]))

        text = "\n".join(lines).strip()
        confidence = round(sum(scores) / len(scores), 4) if scores else None
        return OcrResult(
            text=text,
            provider="paddleocr",
            line_count=len(lines),
            confidence=confidence,
        )

    def _extract_with_tesseract(self, image_path: Path) -> OcrResult:
        try:
            import pytesseract
            from PIL import Image
        except ImportError as exc:
            return OcrResult(
                text="",
                provider="tesseract",
                line_count=0,
                error=f"Tesseract dependencies missing: {exc}",
            )

        try:
            with Image.open(image_path) as image:
                text = pytesseract.image_to_string(image, lang=self.config.ocr_lang)
        except Exception as exc:
            return OcrResult(
                text="",
                provider="tesseract",
                line_count=0,
                error=str(exc),
            )

        cleaned = "\n".join(line.strip() for line in text.splitlines() if line.strip()).strip()
        return OcrResult(
            text=cleaned,
            provider="tesseract",
            line_count=len(cleaned.splitlines()) if cleaned else 0,
        )

    def _paddle_lang(self) -> str:
        lang = self.config.ocr_lang.lower()
        if "chi" in lang or lang.startswith("ch"):
            return "ch"
        if lang.startswith("en"):
            return "en"
        return "ch"


def get_ocr_service() -> OcrService:
    return OcrService()
