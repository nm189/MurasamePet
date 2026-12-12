"""麦克风录音 + 本地 faster-whisper 转写（语音输入用）。

录音需要 sounddevice；转写调用 GPT-SoVITS 运行时里的 faster-whisper，
不占用桌宠自己的环境。
"""

from __future__ import annotations

import subprocess
import sys
import wave
from pathlib import Path

from .config import AsrSettings, PROJECT_ROOT

SAMPLE_RATE = 16000


class AsrError(RuntimeError):
    pass


class Recorder:
    def __init__(self, rate: int = SAMPLE_RATE) -> None:
        self.rate = rate
        self._stream = None
        self._chunks: list[bytes] = []

    @staticmethod
    def available() -> bool:
        try:
            import sounddevice  # noqa: F401
        except Exception:
            return False
        return True

    def start(self) -> None:
        import sounddevice as sd

        if self._stream is not None:
            return
        self._chunks = []

        def callback(indata, frames, time_info, status) -> None:
            self._chunks.append(indata.tobytes())

        self._stream = sd.InputStream(
            samplerate=self.rate,
            channels=1,
            dtype="int16",
            callback=callback,
        )
        self._stream.start()

    def stop(self, path: Path) -> Path:
        stream = self._stream
        self._stream = None
        if stream is None:
            raise AsrError("没有在录音")
        stream.stop()
        stream.close()
        if not self._chunks:
            raise AsrError("没录到声音")

        path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(self.rate)
            handle.writeframes(b"".join(self._chunks))
        self._chunks = []
        return path


def transcribe(wav: Path, settings: AsrSettings, language: str | None = None, timeout: float = 120.0) -> str:
    if not settings.enabled:
        raise AsrError("语音输入已在配置里关闭")
    if not Path(settings.python).exists():
        raise AsrError(f"找不到 ASR 运行时：{settings.python}")
    if not Path(settings.model).exists():
        raise AsrError(f"找不到 ASR 模型：{settings.model}")

    lang = language or settings.language
    script = PROJECT_ROOT / "tools" / "transcribe_once.py"
    command = [
        str(settings.python),
        str(script),
        str(wav),
        str(settings.model),
        lang,
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(PROJECT_ROOT),
        )
    except subprocess.TimeoutExpired as exc:
        raise AsrError("识别超时") from exc
    if result.returncode != 0:
        detail = (result.stderr or "").strip().splitlines()
        raise AsrError(detail[-1] if detail else "识别失败")
    text = result.stdout.strip()
    if not text:
        raise AsrError("没听清，再说一次？")
    return text
