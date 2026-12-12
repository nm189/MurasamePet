"""把核心的 Renderer 调用转成 Qt 信号（跨线程安全）。"""

from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtSignal

from ..protocol import Sentence


class GuiRenderer(QObject):
    state_changed = pyqtSignal(str, str)      # previous, current
    sentence_ready = pyqtSignal(str, str, str)  # emotion, ja, zh
    emotion_changed = pyqtSignal(str, str)

    def on_state(self, previous: str, current: str) -> None:
        self.state_changed.emit(previous, current)

    def on_emotion(self, emotion: str, sound: str = "") -> None:
        self.emotion_changed.emit(emotion, sound)

    def say(self, sentence: Sentence) -> None:
        self.sentence_ready.emit(sentence.emotion, sentence.ja, sentence.zh)

    def close(self) -> None:
        pass
