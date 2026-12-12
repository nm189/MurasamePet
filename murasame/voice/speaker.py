"""逐句发声：合成与播放重叠，边播边合成下一句。

流程：
    enqueue(第 1 句) → 合成 → 开始播放
                          ↘ 同时合成第 2 句（合成线程）
    播放结束 → 第 2 句已经就绪，立刻接着播

打断：stop() 清空队列、停播放、电平归零；正在进行的 HTTP 合成无法中断，
结果会被丢弃（守护线程，不会阻塞退出）。
"""

from __future__ import annotations

import queue
import threading
import time
from typing import Callable

from ..protocol import Sentence
from .playback import FRAME_MS, Player, envelope, wav_info

ErrorHandler = Callable[[Sentence, Exception], None]
StartHandler = Callable[[Sentence, float], None]


class Speaker:
    def __init__(
        self,
        client,
        player: Player,
        on_error: ErrorHandler | None = None,
        warmup_text: str | None = None,
        on_start: StartHandler | None = None,
        mouth_delay_ms: int = 90,
    ) -> None:
        self.client = client
        self.player = player
        self.on_error = on_error
        self.on_start = on_start
        self.mouth_delay_ms = mouth_delay_ms
        self._queue: queue.Queue[Sentence] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._level = 0.0
        self._speaking = False
        self._warmup_text = warmup_text

    # ------------------------------------------------------------------ 状态
    @property
    def level(self) -> float:
        """当前口型开合（0-1），供渲染层每帧读取。"""

        return self._level

    @property
    def speaking(self) -> bool:
        return self._speaking or not self._queue.empty()

    # ------------------------------------------------------------------ 入队
    def start(self) -> None:
        """启动工作线程（可以提前调用，用于启动预热）。"""

        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="speaker", daemon=True)
            self._thread.start()

    def enqueue(self, sentence: Sentence) -> None:
        self.start()
        self._queue.put(sentence)

    # ------------------------------------------------------------------ 工作线程
    def _synthesize(self, sentence: Sentence) -> bytes | None:
        try:
            return self.client.synthesize(sentence)
        except Exception as exc:  # TTS 失败不影响文字
            if self.on_error is not None:
                self.on_error(sentence, exc)
            if self.on_start is not None:
                self.on_start(sentence, 0.0)  # 没声音也要把字幕放出来
            return None

    def _run(self) -> None:
        if self._warmup_text:
            # 启动预热：先合成一句不播放，把模型的第一次慢调用吃掉
            self._synthesize(Sentence("neutral", self._warmup_text, ""))
            self._warmup_text = None

        pending: tuple[Sentence, bytes] | None = None
        while not self._stop.is_set():
            if pending is None:
                try:
                    sentence = self._queue.get(timeout=0.3)
                except queue.Empty:
                    return
                wav = self._synthesize(sentence)
                if wav is None:
                    continue
            else:
                sentence, wav = pending
                pending = None

            if self._stop.is_set():
                return
            playback = self._start_play(sentence, wav)

            # 播放的同时合成下一句
            next_sentence = None
            try:
                next_sentence = self._queue.get_nowait()
            except queue.Empty:
                pass

            prefetch_thread = None
            prefetched: dict[str, bytes | None] = {"wav": None}
            if next_sentence is not None:
                def job(target: Sentence = next_sentence) -> None:
                    prefetched["wav"] = self._synthesize(target)

                prefetch_thread = threading.Thread(target=job, name="speaker-prefetch", daemon=True)
                prefetch_thread.start()

            self._wait_play(playback)

            if prefetch_thread is not None:
                while prefetch_thread.is_alive() and not self._stop.is_set():
                    prefetch_thread.join(timeout=0.1)
                if self._stop.is_set():
                    return
                if prefetched["wav"] is not None:
                    pending = (next_sentence, prefetched["wav"])

    def _start_play(self, sentence: Sentence, wav: bytes):
        try:
            levels = envelope(wav)
            duration = wav_info(wav)[2]
        except Exception:
            levels = []
            duration = 0.0
        if self.on_start is not None:
            self.on_start(sentence, duration)
        self._speaking = True
        worker = threading.Thread(target=self._safe_play, args=(wav,), daemon=True)
        worker.start()
        return worker, levels, time.monotonic()

    def _wait_play(self, playback) -> None:
        worker, levels, started = playback
        while worker.is_alive() and not self._stop.is_set():
            elapsed = time.monotonic() - started - self.mouth_delay_ms / 1000
            index = int(max(0.0, elapsed) * 1000 / FRAME_MS)
            if levels:
                target = levels[index] if index < len(levels) else levels[-1]
                # 张得快、合得慢，口型不那么抖
                rate = 0.65 if target > self._level else 0.25
                self._level = self._level * (1 - rate) + target * rate
            time.sleep(0.02)
        if self._stop.is_set():
            self.player.stop()
        worker.join(timeout=0.5)
        self._level = 0.0
        self._speaking = False

    def _safe_play(self, wav: bytes) -> None:
        try:
            self.player.play(wav)
        except Exception as exc:
            if self.on_error is not None:
                self.on_error(Sentence("neutral", "", ""), exc)

    # ------------------------------------------------------------------ 控制
    def wait(self) -> None:
        thread = self._thread
        if thread is not None:
            thread.join()

    def stop(self) -> None:
        self._stop.set()
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        try:
            self.player.stop()
        except Exception:
            pass
        self._level = 0.0

    def close(self) -> None:
        self.stop()
        self.wait()
