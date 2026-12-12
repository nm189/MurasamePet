"""平台适配器接口占位（QQ / OOPZ 以后接入）。

设计目标：核心不感知平台，一个适配器只做三件事——
收消息、交给 core、把回复发回去。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol


@dataclass(frozen=True)
class IncomingMessage:
    source: str            # qq / oopz / desktop
    conversation_id: str   # 例如 qq:group:123 / oopz:area:channel
    user_id: str
    text: str


ReplyHandler = Callable[[IncomingMessage, str], None]


class Frontend(Protocol):
    name: str

    def start(self) -> None: ...

    def stop(self) -> None: ...

    def send(self, conversation_id: str, text: str) -> None: ...
