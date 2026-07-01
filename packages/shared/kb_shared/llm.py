from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from typing import Any

import httpx
from kb_shared.llm_config import LLMConfig

logger = logging.getLogger(__name__)


def normalize_ollama_base_url(url: str) -> str:
    cleaned = url.strip().rstrip("/")
    if cleaned.endswith("/v1"):
        return cleaned[:-3]
    return cleaned


def extract_assistant_text(message: dict[str, Any] | Any) -> str:
    if isinstance(message, dict):
        data = message
    else:
        data = {}
        content = getattr(message, "content", None)
        if content:
            return str(content).strip()
        model_extra = getattr(message, "model_extra", None) or {}
        if isinstance(model_extra, dict):
            data = {**model_extra, "content": content or ""}
        else:
            data = {"content": content or ""}
        for key in ("reasoning", "thinking"):
            value = getattr(message, key, None)
            if value:
                data[key] = value

    content = str(data.get("content") or "").strip()
    if content:
        return content
    for key in ("thinking", "reasoning"):
        text = str(data.get(key) or "").strip()
        if text:
            return text
    return ""


def extract_stream_delta(message: dict[str, Any] | Any) -> str:
    """Return only user-visible assistant content; never chain-of-thought fields."""
    if isinstance(message, dict):
        return str(message.get("content") or "")
    content = getattr(message, "content", None)
    return str(content) if content else ""


class LLMError(RuntimeError):
    pass


class LLMService:
    def __init__(self, config: LLMConfig) -> None:
        self.config = config

    @property
    def provider(self) -> str:
        return self.config.provider.lower()

    @property
    def model(self) -> str:
        return self.config.model

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        temp = temperature if temperature is not None else self.config.temperature
        tokens = max_tokens if max_tokens is not None else self.config.max_tokens

        if self.provider == "ollama":
            return self._chat_ollama(
                messages, json_mode=json_mode, temperature=temp, max_tokens=tokens
            )
        if self.provider == "openai":
            return self._chat_openai(
                messages, json_mode=json_mode, temperature=temp, max_tokens=tokens
            )
        raise LLMError(f"Unsupported LLM provider: {self.config.provider}")

    def chat_stream(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> Iterator[str]:
        temp = temperature if temperature is not None else self.config.temperature
        tokens = max_tokens if max_tokens is not None else self.config.max_tokens

        if self.provider == "ollama":
            yield from self._chat_stream_ollama(
                messages, json_mode=json_mode, temperature=temp, max_tokens=tokens
            )
            return
        if self.provider == "openai":
            yield from self._chat_stream_openai(
                messages, json_mode=json_mode, temperature=temp, max_tokens=tokens
            )
            return
        raise LLMError(f"Unsupported LLM provider: {self.config.provider}")

    def _chat_ollama(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool,
        temperature: float,
        max_tokens: int,
    ) -> str:
        last_error: str | None = None
        attempts: list[dict[str, Any]] = [
            self._build_ollama_payload(messages, json_mode, temperature, max_tokens),
        ]
        if json_mode:
            attempts.append(
                self._build_ollama_payload(messages, False, temperature, max_tokens)
            )

        url = f"{normalize_ollama_base_url(self.config.ollama_base_url)}/api/chat"
        for index, payload in enumerate(attempts):
            try:
                with httpx.Client(timeout=httpx.Timeout(300.0, connect=10.0)) as client:
                    response = client.post(url, json=payload)
                    if response.status_code >= 500 and index < len(attempts) - 1:
                        last_error = self._format_ollama_http_error(response)
                        logger.warning("Ollama 5xx, retrying (%s): %s", index + 1, last_error)
                        continue
                    response.raise_for_status()
                    data = response.json()
            except httpx.HTTPError as exc:
                last_error = str(exc)
                if index < len(attempts) - 1:
                    logger.warning("Ollama request failed, retrying (%s): %s", index + 1, exc)
                    continue
                detail = self._format_ollama_http_error(exc.response) if isinstance(exc, httpx.HTTPStatusError) and exc.response is not None else last_error
                raise LLMError(
                    f"Ollama 调用失败: {detail}。"
                    "请确认 Ollama 已启动、模型已下载（ollama list），"
                    "并在「系统设置」中测试连接后重试。"
                ) from exc

            message = data.get("message") or {}
            content = extract_assistant_text(message)
            if not content:
                last_error = "Ollama returned empty response"
                continue
            return content

        raise LLMError(last_error or "Ollama returned empty response")

    def _build_ollama_payload(
        self,
        messages: list[dict[str, str]],
        json_mode: bool,
        temperature: float,
        max_tokens: int,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }
        if json_mode and not prefers_plain_json_prompt(self.model):
            payload["format"] = "json"
        return payload

    def _chat_stream_ollama(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool,
        temperature: float,
        max_tokens: int,
    ) -> Iterator[str]:
        payload = self._build_ollama_payload(messages, json_mode, temperature, max_tokens)
        payload["stream"] = True
        if not json_mode:
            payload["think"] = False
        url = f"{normalize_ollama_base_url(self.config.ollama_base_url)}/api/chat"

        try:
            with httpx.Client(timeout=httpx.Timeout(300.0, connect=10.0)) as client:
                with client.stream("POST", url, json=payload) as response:
                    if response.status_code >= 400:
                        response.read()
                        detail = self._format_ollama_http_error(response)
                        raise LLMError(
                            f"Ollama 调用失败: {detail}。"
                            "请确认 Ollama 已启动、模型已下载（ollama list），"
                            "并在「系统设置」中测试连接后重试。"
                        )
                    emitted = False
                    for line in response.iter_lines():
                        if not line:
                            continue
                        try:
                            data = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        message = data.get("message") or {}
                        content = extract_stream_delta(message)
                        if content:
                            emitted = True
                            yield content
                        if data.get("done"):
                            break
        except LLMError:
            raise
        except httpx.HTTPError as exc:
            detail = (
                self._format_ollama_http_error(exc.response)
                if isinstance(exc, httpx.HTTPStatusError) and exc.response is not None
                else str(exc)
            )
            raise LLMError(
                f"Ollama 流式调用失败: {detail}。"
                "请确认 Ollama 已启动、模型已下载（ollama list），"
                "并在「系统设置」中测试连接后重试。"
            ) from exc

        if not emitted:
            raise LLMError("Ollama returned empty stream")

    def _chat_stream_openai(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool,
        temperature: float,
        max_tokens: int,
    ) -> Iterator[str]:
        if not self.config.openai_api_key:
            raise LLMError("OpenAI API Key 未配置")

        from openai import OpenAI

        client_kwargs: dict[str, Any] = {"api_key": self.config.openai_api_key}
        if self.config.openai_base_url:
            client_kwargs["base_url"] = self.config.openai_base_url

        client = OpenAI(**client_kwargs)
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if json_mode and not prefers_plain_json_prompt(self.model):
            kwargs["response_format"] = {"type": "json_object"}

        try:
            stream = client.chat.completions.create(**kwargs)
        except Exception as exc:
            raise LLMError(f"OpenAI stream request failed: {exc}") from exc

        emitted = False
        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            content = extract_stream_delta(delta)
            if content:
                emitted = True
                yield content

        if not emitted:
            raise LLMError("OpenAI returned empty stream")

    @staticmethod
    def _format_ollama_http_error(response: httpx.Response) -> str:
        try:
            data = response.json()
            if isinstance(data, dict) and data.get("error"):
                return f"HTTP {response.status_code} — {data['error']}"
        except Exception:
            pass
        text = response.text.strip()
        if text:
            return f"HTTP {response.status_code} — {text[:300]}"
        return f"HTTP {response.status_code}"

    def _chat_openai(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool,
        temperature: float,
        max_tokens: int,
    ) -> str:
        if not self.config.openai_api_key:
            raise LLMError("OpenAI API Key 未配置")

        from openai import OpenAI

        client_kwargs: dict[str, Any] = {"api_key": self.config.openai_api_key}
        if self.config.openai_base_url:
            client_kwargs["base_url"] = self.config.openai_base_url

        client = OpenAI(**client_kwargs)
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode and not prefers_plain_json_prompt(self.model):
            kwargs["response_format"] = {"type": "json_object"}

        try:
            response = client.chat.completions.create(**kwargs)
        except Exception as exc:
            raise LLMError(f"OpenAI request failed: {exc}") from exc

        content = extract_assistant_text(response.choices[0].message)
        if not content:
            raise LLMError(
                "模型返回为空。若使用 minimax-m3:cloud 等推理模型，"
                "请改用「Ollama」供应商、地址填 http://localhost:11434（不要加 /v1），"
                "或增大最大输出 Token。"
            )
        return content

    def check_health(self) -> dict[str, str]:
        if self.provider == "ollama":
            try:
                with httpx.Client(timeout=httpx.Timeout(5.0, connect=3.0)) as client:
                    response = client.get(
                        f"{normalize_ollama_base_url(self.config.ollama_base_url)}/api/tags"
                    )
                    response.raise_for_status()
                return {"status": "ok", "provider": "ollama", "model": self.model}
            except Exception as exc:
                return {
                    "status": "unavailable",
                    "provider": "ollama",
                    "detail": str(exc),
                }

        if self.provider == "openai":
            if not self.config.openai_api_key:
                return {
                    "status": "unavailable",
                    "provider": "openai",
                    "detail": "OpenAI API Key 未配置",
                }
            return {"status": "ok", "provider": "openai", "model": self.model}

        return {
            "status": "unavailable",
            "provider": self.provider,
            "detail": "unknown provider",
        }


def list_ollama_models(base_url: str) -> list[str]:
    url = f"{normalize_ollama_base_url(base_url)}/api/tags"
    with httpx.Client(timeout=httpx.Timeout(8.0, connect=3.0)) as client:
        response = client.get(url)
        response.raise_for_status()
        data = response.json()
    models = data.get("models") or []
    names: list[str] = []
    for item in models:
        name = item.get("name")
        if name:
            names.append(str(name))
    return sorted(names)


def prefers_plain_json_prompt(model: str) -> bool:
    name = model.lower()
    return ":cloud" in name or "minimax" in name or "deepseek-r" in name


def _strip_code_fence(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def _json_candidates(text: str) -> list[str]:
    cleaned = _strip_code_fence(text)
    candidates = [cleaned]
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        candidates.append(cleaned[start : end + 1])
    return candidates


def _close_truncated_json(text: str) -> str | None:
    start = text.find("{")
    if start < 0:
        return None
    fragment = text[start:]
    if fragment.count("{") <= fragment.count("}"):
        return None
    closed = fragment.rstrip()
    if closed and closed[-1] not in "}]":
        closed += '"'
    open_braces = closed.count("{") - closed.count("}")
    open_brackets = closed.count("[") - closed.count("]")
    closed += "]" * max(0, open_brackets)
    closed += "}" * max(0, open_braces)
    return closed


def parse_json_response(text: str) -> dict[str, Any]:
    last_error: json.JSONDecodeError | None = None
    seen: set[str] = set()
    for candidate in _json_candidates(text):
        if candidate in seen:
            continue
        seen.add(candidate)
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError as exc:
            last_error = exc
            repaired = _close_truncated_json(candidate)
            if repaired and repaired not in seen:
                seen.add(repaired)
                try:
                    data = json.loads(repaired)
                except json.JSONDecodeError as repair_exc:
                    last_error = repair_exc
                    continue
            else:
                continue
        if isinstance(data, dict):
            return data
        raise LLMError("LLM JSON output must be an object")

    detail = str(last_error) if last_error else "invalid JSON"
    raise LLMError(f"Failed to parse LLM JSON output: {detail}")
