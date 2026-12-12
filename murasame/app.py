"""核心应用：把后端、记忆、状态、渲染串起来。

刻意不做任何 UI/平台相关的事：
* CLI 与 GUI 共用同一个核心；
* Live2D 只实现 Renderer；
* QQ / OOPZ 以后只实现 Frontend。
"""

from __future__ import annotations

import logging
import threading
from collections import deque
from datetime import date, datetime
from pathlib import Path

from . import desktop, time_context
from .config import Settings
from .events import EventBus
from .llm.base import ChatBackend
from .memory.consolidate import ConsolidationResult, PendingResult, consolidate, consolidate_pending
from .memory.recall import due_open_loops, format_memory_block, recall
from .memory.store import MemoryStore
from .protocol import Sentence, parse_line
from .render.base import Renderer
from .state import PetState, StateMachine
from .voice.sfx import SfxPlayer
from .voice.speaker import Speaker

logger = logging.getLogger(__name__)

DEFAULT_PERSONA = "你是丛雨，寄宿在神刀「丛雨丸」中的刀灵。自称本座，称用户为主人。"


class MurasameApp:
    def __init__(
        self,
        settings: Settings,
        backend: ChatBackend,
        renderer: Renderer,
        store: MemoryStore | None = None,
        bus: EventBus | None = None,
        speaker: Speaker | None = None,
        sfx_player: SfxPlayer | None = None,
    ) -> None:
        self.settings = settings
        self.backend = backend
        self.renderer = renderer
        self.speaker = speaker
        self.sfx_player = sfx_player
        if self.speaker is not None:
            self.speaker.on_start = self._on_play_start
        self.store = store or MemoryStore(settings.memory)
        self.bus = bus or EventBus()
        self.state = StateMachine(self._on_state)
        self.history: deque[dict[str, str]] = deque(maxlen=24)
        self.last_activity: datetime | None = datetime.now()
        # 本轮主要情绪：同一条回复里不逐句跳表情
        self._turn_emotion: str | None = None
        # 打断标记：interrupt() 置位，_stream/_say 检查后立刻收手
        self._cancel = threading.Event()
        # 本轮注入的未完事项，回复成功后标记为已提醒
        self._pending_loops: list[str] = []

        for message in self.store.recent_messages(24):
            self.history.append({"role": message.role, "content": message.text})

    # ------------------------------------------------------------------ 状态
    def _on_state(self, previous: PetState, current: PetState) -> None:
        self.bus.emit("state", previous=previous.value, current=current.value)
        self.renderer.on_state(previous.value, current.value)

    @property
    def busy(self) -> bool:
        return self.state.state is not PetState.IDLE

    # ------------------------------------------------------------------ 提示词
    def _persona(self) -> str:
        try:
            return self.settings.persona_path.read_text(encoding="utf-8").strip()
        except OSError:
            logger.warning("人设文件不存在：%s", self.settings.persona_path)
            return DEFAULT_PERSONA

    def _system_messages(self, query: str) -> list[dict[str, str]]:
        memories = recall(query, self.store.longterm(), k=5)
        loops = due_open_loops(self.store.open_loops())
        self._pending_loops = [loop.id for loop in loops]
        block = format_memory_block(memories, loops)
        content = self._persona() + "\n\n" + time_context.build().prompt_block()
        if self.settings.desktop.enabled:
            foreground = desktop.context_block(self.settings.desktop.max_title)
            if foreground:
                content = f"{content}\n\n{foreground}"
        if block:
            content = f"{content}\n\n{block}"
        return [{"role": "system", "content": content}]

    # ------------------------------------------------------------------ 生成
    def _emotion(self, sentence: Sentence) -> None:
        on_emotion = getattr(self.renderer, "on_emotion", None)
        if callable(on_emotion):
            # 一轮回复只换一次表情；避免三句话三种表情
            if self._turn_emotion is None:
                self._turn_emotion = sentence.emotion
            on_emotion(self._turn_emotion, sentence.sound)

    def _render(self, sentence: Sentence) -> None:
        """字幕/表情/音效在真正开始发声时出现。"""

        self._emotion(sentence)
        self.bus.emit("sentence", sentence=sentence)
        self.renderer.say(sentence)
        if self.sfx_player is not None and sentence.sound:
            self.sfx_player.play(sentence.sound)

    def _on_play_start(self, sentence: Sentence, duration: float) -> None:
        self._render(sentence)

    def _say(self, sentence: Sentence) -> None:
        if self._cancel.is_set():
            return
        if self.state.state is PetState.THINKING:
            self.state.set(PetState.SPEAKING)
        # 表情跟着"要说的这句话"立刻换，不等合成完；播放开始时再确认一次
        self._emotion(sentence)
        if self.speaker is None:
            self._render(sentence)
        else:
            self.speaker.enqueue(sentence)

    def _stream(self, messages: list[dict[str, str]]) -> list[Sentence]:
        self._cancel.clear()
        self.state.set(PetState.THINKING)
        sentences: list[Sentence] = []
        buffer = ""
        try:
            for delta in self.backend.stream(messages):
                if self._cancel.is_set():
                    return []
                buffer += delta
                *lines, buffer = buffer.split("\n")
                for line in lines:
                    sentence = parse_line(line)
                    if sentence is not None:
                        sentences.append(sentence)
                        self._say(sentence)
        except Exception as exc:  # 网络、Key、格式都可能出错
            logger.exception("对话失败")
            self.bus.emit("error", message=str(exc))
            if self.speaker is not None:
                self.speaker.stop()
            self._recover()
            raise

        if self._cancel.is_set():
            return []
        if buffer.strip():
            sentence = parse_line(buffer)
            if sentence is not None:
                sentences.append(sentence)
                self._say(sentence)

        if not sentences:
            self._recover()
        return sentences

    def _finish(self, sentences: list[Sentence], *, store_user: str | None) -> None:
        # 历史里回放完整协议行：模型看到 "[情绪] 日文 | 中文" 才会照着格式说
        turn_emotion = self._turn_emotion or (sentences[0].emotion if sentences else "neutral")
        reply = "\n".join(
            f"[{turn_emotion}] {sentence.ja} | {sentence.zh}"
            + (f" | {sentence.sound}" if sentence.sound else "")
            for sentence in sentences
        )
        self.store.append_message("assistant", reply)
        if store_user is not None:
            self.history.append({"role": "user", "content": store_user})
        self.history.append({"role": "assistant", "content": reply})
        if store_user is not None and self._pending_loops:
            self.store.mark_loops_asked(self._pending_loops)
            self._pending_loops = []
        if self.speaker is not None:
            self.speaker.wait()
        self.state.set(PetState.IDLE)
        self.last_activity = datetime.now()

    # ------------------------------------------------------------------ 对话
    def respond(self, text: str) -> list[Sentence]:
        clean = text.strip()
        if not clean:
            return []

        self.store.append_message("user", clean)
        self.bus.emit("user_text", text=clean)

        self._turn_emotion = None
        messages = self._system_messages(clean) + list(self.history)
        messages.append({"role": "user", "content": clean})

        sentences = self._stream(messages)
        if not sentences:
            return []
        self._finish(sentences, store_user=clean)
        return sentences

    def speak_hint(self, hint: str) -> list[Sentence]:
        """主动开口：hint 不进记忆，只作为这一轮的系统事件。"""

        if self.busy:
            return []
        self._turn_emotion = None
        messages = self._system_messages(hint) + list(self.history)
        messages.append({"role": "user", "content": f"（{hint}）"})
        sentences = self._stream(messages)
        if not sentences:
            return []
        self._finish(sentences, store_user=None)
        return sentences

    def interrupt(self) -> None:
        """打断：停止发声、取消当前生成，回到空闲。"""

        self._cancel.set()
        if self.speaker is not None:
            self.speaker.stop()
        if self.sfx_player is not None:
            self.sfx_player.stop()
        if self.state.state in (PetState.THINKING, PetState.SPEAKING, PetState.LISTENING):
            self.state.set(PetState.IDLE)

    def _recover(self) -> None:
        try:
            if self.state.state is not PetState.IDLE:
                self.state.set(PetState.ERROR)
                self.state.set(PetState.IDLE)
        except Exception:  # 状态机兜底，避免错误路径再抛错
            logger.debug("恢复状态失败", exc_info=True)

    # ------------------------------------------------------------------ 记忆整理
    def consolidate(
        self,
        day: str | None = None,
        *,
        force: bool = True,
        min_new: int = 1,
    ) -> PendingResult | ConsolidationResult:
        """后台/手动整理；不改变桌宠状态，也不再叫“睡觉”。"""

        if self.busy:
            raise RuntimeError("正在对话，不能整理记忆")
        if day:
            return consolidate(self.store, self.backend, day)
        self.bus.emit("memory_start")
        result = consolidate_pending(
            self.store,
            self.backend,
            force=force,
            min_new=min_new,
            max_days=max(1, self.settings.memory.consolidate_max_days),
        )
        self.bus.emit("memory_done", result=result)
        return result

    # ------------------------------------------------------------------ 记忆操作
    def memories(self):
        return self.store.longterm()

    def recall(self, query: str):
        return recall(query, self.store.longterm())

    def forget(self, query: str) -> int:
        return self.store.forget(query)

    def loops(self):
        return self.store.open_loops()

    def complete_loop(self, loop_id: str) -> bool:
        return self.store.set_loop_status(loop_id, "done")

    def remove_loop(self, loop_id: str) -> bool:
        return self.store.remove_loop(loop_id)

    def summary_days(self) -> list[str]:
        return self.store.summary_days()

    def read_summary(self, day: str) -> str:
        return self.store.read_summary(day)

    def stats(self) -> dict[str, int]:
        return self.store.stats()

    def today(self) -> str:
        return date.today().isoformat()

    def shutdown(self) -> None:
        self._cancel.set()
        try:
            if self.speaker is not None:
                self.speaker.close()
            if self.sfx_player is not None:
                self.sfx_player.stop()
            self.renderer.close()
        finally:
            self.store.rotate()
