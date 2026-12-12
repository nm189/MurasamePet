"""极简事件总线。

核心逻辑不直接依赖 UI：状态、台词、错误都通过事件抛出，
以后接 PyQt 窗口、QQ、OOPZ 时各订阅各的。
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable

Handler = Callable[..., None]


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = defaultdict(list)

    def on(self, topic: str, handler: Handler) -> None:
        self._handlers[topic].append(handler)

    def emit(self, topic: str, **payload: Any) -> None:
        for handler in list(self._handlers[topic]):
            try:
                handler(**payload)
            except Exception:  # 表现层出错不能影响对话
                import logging

                logging.getLogger(__name__).exception("事件处理失败: %s", topic)
