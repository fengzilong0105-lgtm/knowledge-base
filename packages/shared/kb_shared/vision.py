from __future__ import annotations

import base64
import logging
from dataclasses import dataclass
from pathlib import Path

import httpx

from kb_shared.image_utils import guess_image_mime, load_image_bytes
from kb_shared.llm import LLMError, normalize_ollama_base_url
from kb_shared.runtime_config import get_effective_vision_config
from kb_shared.vision_config import VisionConfig

logger = logging.getLogger(__name__)

VISION_PROMPT = """请详细描述这张图片的内容，输出中文，结构如下：
1. 场景与主体：画面中的主要对象、人物、界面或环境
2. 文字信息：图片中可见的文字（若无则写“无明显文字”）
3. 图表/界面说明：若为图表、流程图、截图、表格，请说明其含义和关键信息
4. 检索摘要：用 1-2 句话概括，便于后续文本检索"""


@dataclass
class VisionResult:
    description: str
    provider: str
    model: str
    error: str | None = None


class VisionService:
    def __init__(self, config: VisionConfig | None = None) -> None:
        self.config = config or get_effective_vision_config()

    @property
    def enabled(self) -> bool:
        return self.config.enabled and self.config.provider != "none"

    def describe_image(self, image_path: Path) -> VisionResult:
        if not self.enabled:
            return VisionResult(
                description="",
                provider="none",
                model="",
                error="Vision description disabled",
            )

        data = load_image_bytes(image_path)
        mime_type = guess_image_mime(image_path)
        if self.config.provider == "ollama":
            return self._describe_ollama(data, mime_type)
        if self.config.provider == "openai":
            return self._describe_openai(data, mime_type)
        return VisionResult(
            description="",
            provider=self.config.provider,
            model=self.config.model,
            error=f"Unsupported vision provider: {self.config.provider}",
        )

    def _describe_ollama(self, data: bytes, mime_type: str) -> VisionResult:
        encoded = base64.b64encode(data).decode("ascii")
        payload = {
            "model": self.config.model,
            "messages": [
                {
                    "role": "user",
                    "content": VISION_PROMPT,
                    "images": [encoded],
                }
            ],
            "stream": False,
            "options": {
                "temperature": self.config.temperature,
                "num_predict": self.config.max_tokens,
            },
        }
        url = f"{normalize_ollama_base_url(self.config.ollama_base_url)}/api/chat"
        try:
            with httpx.Client(timeout=httpx.Timeout(300.0, connect=10.0)) as client:
                response = client.post(url, json=payload)
                response.raise_for_status()
                body = response.json()
        except Exception as exc:
            return VisionResult(
                description="",
                provider="ollama",
                model=self.config.model,
                error=str(exc),
            )

        message = body.get("message") or {}
        content = str(message.get("content") or "").strip()
        if not content:
            return VisionResult(
                description="",
                provider="ollama",
                model=self.config.model,
                error="Ollama vision returned empty response",
            )
        return VisionResult(
            description=content,
            provider="ollama",
            model=self.config.model,
        )

    def _describe_openai(self, data: bytes, mime_type: str) -> VisionResult:
        if not self.config.openai_api_key:
            return VisionResult(
                description="",
                provider="openai",
                model=self.config.model,
                error="OpenAI API Key 未配置",
            )

        try:
            from openai import OpenAI
        except ImportError as exc:
            return VisionResult(
                description="",
                provider="openai",
                model=self.config.model,
                error=f"OpenAI SDK missing: {exc}",
            )

        encoded = base64.b64encode(data).decode("ascii")
        client_kwargs: dict = {"api_key": self.config.openai_api_key}
        if self.config.openai_base_url:
            client_kwargs["base_url"] = self.config.openai_base_url

        client = OpenAI(**client_kwargs)
        try:
            response = client.chat.completions.create(
                model=self.config.model,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": VISION_PROMPT},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:{mime_type};base64,{encoded}",
                                },
                            },
                        ],
                    }
                ],
            )
        except Exception as exc:
            return VisionResult(
                description="",
                provider="openai",
                model=self.config.model,
                error=str(exc),
            )

        content = str(response.choices[0].message.content or "").strip()
        if not content:
            return VisionResult(
                description="",
                provider="openai",
                model=self.config.model,
                error="OpenAI vision returned empty response",
            )
        return VisionResult(
            description=content,
            provider="openai",
            model=self.config.model,
        )

    def check_health(self) -> dict[str, str]:
        if not self.enabled:
            return {
                "status": "disabled",
                "provider": "none",
                "model": self.config.model,
            }

        if self.config.provider == "ollama":
            try:
                with httpx.Client(timeout=httpx.Timeout(5.0, connect=3.0)) as client:
                    response = client.get(
                        f"{normalize_ollama_base_url(self.config.ollama_base_url)}/api/tags"
                    )
                    response.raise_for_status()
                return {
                    "status": "ok",
                    "provider": "ollama",
                    "model": self.config.model,
                }
            except Exception as exc:
                return {
                    "status": "unavailable",
                    "provider": "ollama",
                    "model": self.config.model,
                    "detail": str(exc),
                }

        if self.config.provider == "openai":
            if not self.config.openai_api_key:
                return {
                    "status": "unavailable",
                    "provider": "openai",
                    "model": self.config.model,
                    "detail": "OpenAI API Key 未配置",
                }
            return {
                "status": "ok",
                "provider": "openai",
                "model": self.config.model,
            }

        return {
            "status": "unavailable",
            "provider": self.config.provider,
            "model": self.config.model,
            "detail": "unknown provider",
        }


def get_vision_service() -> VisionService:
    return VisionService()
