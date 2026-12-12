"""唱歌：播放整首歌，按包络驱动口型，按 LRC 推送歌词。"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

from ..music import Song, load_lyrics, to_wav
from .playback import FRAME_MS, Player, envelope, wav_info

LineHandler = Callable[[str], None]
ErrorHandler = Callable[[str], None]


class Singer:
    def __init__(
        self,
        player: Player,
        on_line: LineHandler | None = None,
        on_finish: Callable[[], None] | None = None,
        on_error: ErrorHandler | None = None,
        cache_dir: Path | None = None,
    ) -> None:
        self.player = player
        self.on_line = on_line
        self.on_finish = on_finish
        self.on_error = on_error
        self.cache_dir = cache_dir
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._level = 0.0
        self._gen = 0
        self._lock = threading.Lock()

    @property
    def level(self) -> float:
        return self._level

    @property
    def singing(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def sing(self, song: Song) -> bool:
        self.stop()
        try:
            wav_path = to_wav(song, self.cache_dir)
            data = wav_path.read_bytes()
            lyrics = load_lyrics(song)
        except Exception as exc:
            if self.on_error is not None:
                self.on_error(str(exc))
            return False

        with self._lock:
            self._gen += 1
            generation = self._gen
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._run,
                args=(generation, data, lyrics),
                name="singer",
                daemon=True,
            )
            self._thread.start()
        return True

    def _safe_play(self, data: bytes) -> None:
        try:
            self.player.play(data)
        except Exception as exc:
            if self.on_error is not None:
                self.on_error(str(exc))

    def _run(self, generation: int, data: bytes, lyrics: list[tuple[float, str]]) -> None:
        try:
            levels = envelope(data)
            wav_info(data)
        except Exception as exc:
            if self.on_error is not None:
                self.on_error(f"音频读取失败：{exc}")
            return

        worker = threading.Thread(target=self._safe_play, args=(data,), daemon=True)
        worker.start()
        started = time.monotonic()
        index = 0
        while worker.is_alive() and not self._stop.is_set():
            elapsed = time.monotonic() - started
            frame = int(elapsed * 1000 / FRAME_MS)
            if levels:
                target = levels[frame] if frame < len(levels) else 0.0
                rate = 0.65 if target > self._level else 0.25
                self._level = self._level * (1 - rate) + target * rate
            while index < len(lyrics) and lyrics[index][0] <= elapsed:
                text = lyrics[index][1].strip()
                if text and self.on_line is not None:
                    self.on_line(text)
                index += 1
            time.sleep(0.02)

        if self._stop.is_set():
            try:
                self.player.stop()
            except Exception:
                pass
        worker.join(timeout=0.5)
        self._level = 0.0
        if generation == self._gen and self.on_finish is not None:
            self.on_finish()

    def stop(self) -> None:
        with self._lock:
            self._gen += 1
            self._stop.set()
        try:
            self.player.stop()
        except Exception:
            pass
        self._level = 0.0

    def close(self) -> None:
        self.stop()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=2)
