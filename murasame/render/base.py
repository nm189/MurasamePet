"""渲染接口占位。

以后接入 live2d-py 时，实现 Renderer：
* on_state 切换 idle/thinking/sleeping 的表情与动作；
* say 播报一句台词（口型由音频幅度驱动，不在这里做）；
* 睡觉时进入闭眼 + Zzz。
"""

from __future__ import annotations

import logging
from typing import Protocol

from ..protocol import Sentence

logger = logging.getLogger(__name__)


class Renderer(Protocol):
    def on_state(self, previous: str, current: str) -> None: ...

    def say(self, sentence: Sentence) -> None: ...

    def close(self) -> None: ...


class LogRenderer:
    """最简单的实现：把表现打到日志里，方便没有 UI 时调试。"""

    def on_state(self, previous: str, current: str) -> None:
        logger.info("状态 %s -> %s", previous, current)

    def say(self, sentence: Sentence) -> None:
        logger.info("她说 [%s] %s", sentence.emotion, sentence.zh)

    def close(self) -> None:
        pass
