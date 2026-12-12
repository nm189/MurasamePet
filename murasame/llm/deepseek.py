"""DeepSeek Chat Completions 后端（仅标准库）。"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Iterator

from ..config import LLMSettings
from .base import LLMError


class DeepSeekBackend:
    def __init__(self, settings: LLMSettings, api_key: str | None = None) -> None:
        self.settings = settings
        self._api_key = api_key if api_key is not None else os.environ.get(settings.api_key_env, "")
        if not self._api_key.strip():
            raise LLMError(f"未设置 API Key（环境变量 {settings.api_key_env}）")
        self._url = settings.base_url.rstrip("/") + "/chat/completions"

    def set_api_key(self, key: str) -> None:
        self._api_key = key.strip()

    def _open(self, messages: list[dict[str, str]], stream: bool):
        payload: dict[str, object] = {
            "model": self.settings.model,
            "messages": messages,
            "temperature": self.settings.temperature,
            "max_tokens": self.settings.max_tokens,
            "stream": stream,
        }
        if not stream:
            payload["response_format"] = {"type": "json_object"}
        request = urllib.request.Request(
            self._url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        try:
            return urllib.request.urlopen(request, timeout=self.settings.timeout)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            raise LLMError(f"DeepSeek HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise LLMError(f"DeepSeek 连接失败: {exc.reason}") from exc

    def stream(self, messages: list[dict[str, str]]) -> Iterator[str]:
        with self._open(messages, stream=True) as response:
            for raw in response:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError:
                    continue
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                text = delta.get("content")
                if text:
                    yield text

    def complete(self, messages: list[dict[str, str]]) -> str:
        with self._open(messages, stream=False) as response:
            payload = json.loads(response.read().decode("utf-8"))
        try:
            return str(payload["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("DeepSeek 返回格式异常") from exc
