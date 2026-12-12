"""离线 Mock 后端：没有 API Key 时也能跑通整条链路。"""

from __future__ import annotations

import json
import re
from typing import Iterator

from .base import LLMError

_USER_LINE = re.compile(r"^-\s*(用户|user)[:：]\s*(.+)$")


class MockBackend:
    def stream(self, messages: list[dict[str, str]]) -> Iterator[str]:
        for line in self._reply(messages).splitlines():
            yield line + "\n"

    def complete(self, messages: list[dict[str, str]]) -> str:
        return json.dumps(self._memory_json(messages), ensure_ascii=False)

    @staticmethod
    def _last_user(messages: list[dict[str, str]]) -> str:
        for message in reversed(messages):
            if message.get("role") == "user":
                return message.get("content", "")
        return ""

    def _reply(self, messages: list[dict[str, str]]) -> str:
        text = self._last_user(messages)
        if any(word in text for word in ("晚安", "睡", "去休息")):
            return "[bashful] おやすみ、ご主人。|晚安，主人。"
        if any(word in text for word in ("名字", "我是谁", "还记得")):
            return "[bashful] ご主人のことは、忘れるわけがない。|主人的事，本座怎么会忘。"
        if "忘" in text:
            return "[neutral] わかった、忘れてあげる。|知道了，本座忘掉就是了。"
        if "你好" in text or "在吗" in text:
            return "[happy] こんにちは、ご主人。|你好，主人。"
        if any(word in text for word in ("生气", "讨厌")):
            return "[angry] べ、別に怒ってないし。|才、才没有生气呢。"
        return "[neutral] ふむ、そういうことか。|嗯，原来是这样。\n[happy] もっと聞かせて、ご主人。|再多说点嘛，主人。"

    def _memory_json(self, messages: list[dict[str, str]]) -> dict[str, object]:
        transcript = self._last_user(messages)
        memories: list[dict[str, object]] = []
        for line in transcript.splitlines():
            match = _USER_LINE.match(line.strip())
            if not match:
                continue
            content = match.group(2).strip()
            if len(content) < 6 or not any(word in content for word in ("我", "喜欢", "讨厌", "要", "怕")):
                continue
            memories.append(
                {
                    "kind": "fact",
                    "text": content,
                    "evidence": content,
                    "importance": 0.6,
                    "emotion": "neutral",
                }
            )
            if len(memories) >= 3:
                break
        if not memories:
            raise LLMError("mock: 这段对话里没有可提炼的记忆")
        return {
            "memories": memories,
            "open_loops": [],
            "summary": "（mock）今天聊了些日常。",
        }
