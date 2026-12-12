"""后台线程：对话与整理记忆都不能阻塞 UI。"""

from __future__ import annotations

from PyQt6.QtCore import QThread, pyqtSignal


class TurnWorker(QThread):
    failed = pyqtSignal(str)

    def __init__(self, core, text: str) -> None:
        super().__init__()
        self._core = core
        self._text = text

    def run(self) -> None:
        try:
            self._core.respond(self._text)
        except Exception as exc:
            self.failed.emit(str(exc))


class MemoryWorker(QThread):
    failed = pyqtSignal(str)
    done = pyqtSignal(object)

    def __init__(self, core, *, force: bool = False, min_new: int = 1) -> None:
        super().__init__()
        self._core = core
        self._force = force
        self._min_new = min_new

    def run(self) -> None:
        try:
            self.done.emit(self._core.consolidate(force=self._force, min_new=self._min_new))
        except Exception as exc:
            self.failed.emit(str(exc))


class HintWorker(QThread):
    """主动开口（时间问候 / 节日 / 点击互动）。"""

    failed = pyqtSignal(str)

    def __init__(self, core, hint: str) -> None:
        super().__init__()
        self._core = core
        self._hint = hint

    def run(self) -> None:
        try:
            self._core.speak_hint(self._hint)
        except Exception as exc:
            self.failed.emit(str(exc))
