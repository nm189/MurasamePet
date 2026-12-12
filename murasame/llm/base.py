"""对话后端的统一接口。"""

from __future__ import annotations

from typing import Iterator, Protocol


class LLMError(RuntimeError):
    pass


class ChatBackend(Protocol):
    def stream(self, messages: list[dict[str, str]]) -> Iterator[str]:
        """流式返回模型输出的文本增量。"""
        ...

    def complete(self, messages: list[dict[str, str]]) -> str:
        """一次性返回完整文本（记忆整理等后台任务用）。"""
        ...
