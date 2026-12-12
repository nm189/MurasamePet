"""把识别放进 QThread，避免卡住界面。"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QThread, pyqtSignal

from ..asr import transcribe
from ..config import AsrSettings


class AsrWorker(QThread):
    done = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, wav: Path, settings: AsrSettings, language: str | None = None) -> None:
        super().__init__()
        self.wav = wav
        self.settings = settings
        self.language = language

    def run(self) -> None:
        try:
            self.done.emit(transcribe(self.wav, self.settings, self.language))
        except Exception as exc:
            self.failed.emit(str(exc))
