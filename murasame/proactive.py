"""主动说话的节流器。

原则：
* 意向度决定空闲/冷却的随机区间，不再固定一个死板阈值；
* 节日 > 时段问候 > 空闲搭话，状态落盘，重启不会重复问候；
* 只在 8:00-23:00、非忙碌时开口。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .config import ProactiveSettings
from .time_context import build, greeting_hint

IDLE_HINTS = (
    "主人已经安静了一会儿。用轻松的语气问一句在做什么，别太打扰。",
    "主动找个日常话题，比如问问主人今天过得怎么样。",
    "轻轻提一句你一直在旁边，问主人要不要休息一下。",
    "用丛雨的口吻说有点无聊，想和主人说说话，但不要黏人。",
)


@dataclass
class ProactivePrompt:
    key: str
    text: str


@dataclass
class _State:
    last_spoke: str | None = None
    greeted: list[str] = field(default_factory=list)


class ProactiveScheduler:
    def __init__(
        self,
        path: str | Path,
        settings: ProactiveSettings | None = None,
        clock=datetime.now,
    ) -> None:
        self.path = Path(path)
        self.settings = settings or ProactiveSettings()
        self.clock = clock
        self._state = self._load()

    def configure(self, settings: ProactiveSettings) -> None:
        """设置界面保存后立即生效，不用重启。"""

        self.settings = settings

    def _load(self) -> _State:
        if not self.path.exists():
            return _State()
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return _State()
        greeted = payload.get("greeted", [])
        return _State(
            last_spoke=payload.get("last_spoke"),
            greeted=[str(item) for item in greeted] if isinstance(greeted, list) else [],
        )

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps({"last_spoke": self._state.last_spoke, "greeted": self._state.greeted}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _since_last(self, now: datetime) -> timedelta | None:
        if not self._state.last_spoke:
            return None
        try:
            return now - datetime.fromisoformat(self._state.last_spoke)
        except ValueError:
            return None

    def _threshold_seconds(self, kind: str, anchor: str, bounds: tuple[int, int]) -> float:
        """同一个锚点（上次开口/上次活动）内保持稳定的随机阈值。"""

        seed = f"{kind}|{anchor}|{self.settings.eagerness}|{bounds[0]}|{bounds[1]}"
        digest = hashlib.sha256(seed.encode("utf-8")).digest()
        ratio = int.from_bytes(digest[:8], "big") / 2**64
        return bounds[0] + (bounds[1] - bounds[0]) * ratio

    def due(self, last_activity: datetime | None, busy: bool) -> ProactivePrompt | None:
        now = self.clock()
        if busy or not self.settings.enabled:
            return None
        if not (self.settings.active_start <= now.hour < self.settings.active_end):
            return None

        since = self._since_last(now)
        if since is not None and self._state.last_spoke:
            cooldown = timedelta(
                seconds=self._threshold_seconds(
                    "cooldown", self._state.last_spoke, self.settings.cooldown_range()
                )
            )
            if since < cooldown:
                return None

        today = now.date().isoformat()
        context = build(now)
        if context.festivals:
            names = "、".join(festival.name for festival in context.festivals)
            key = f"festival:{today}:{names}"
            if key not in self._state.greeted:
                return ProactivePrompt(key, greeting_hint(context))

        key = f"period:{today}:{context.period}"
        if key not in self._state.greeted:
            return ProactivePrompt(key, greeting_hint(context))

        idle_after = timedelta(
            seconds=self._threshold_seconds(
                "idle", last_activity.isoformat() if last_activity else "", self.settings.idle_range()
            )
        )
        if last_activity is not None and now - last_activity >= idle_after:
            # 不按小时只允许一次：重复频率交给随机冷却控制
            hint = IDLE_HINTS[(now.hour + now.minute // 10) % len(IDLE_HINTS)]
            return ProactivePrompt(f"idle:{now.isoformat()}", hint)

        return None

    def mark(self, prompt: ProactivePrompt) -> None:
        self._state.last_spoke = self.clock().isoformat(timespec="seconds")
        if prompt.key not in self._state.greeted:
            self._state.greeted.append(prompt.key)
        self._state.greeted = self._state.greeted[-200:]
        self._save()
