"""记忆数据模型。"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass(frozen=True)
class RawMessage:
    id: str
    ts: str
    role: str
    text: str


@dataclass
class MemoryRecord:
    id: str
    kind: str          # fact / preference / event / relationship
    text: str
    evidence: str      # 用户原话片段，必须是记忆的依据
    importance: float  # 0-1
    emotion: str
    date: str          # YYYY-MM-DD
    source_ids: list[str] = field(default_factory=list)
    status: str = "active"   # active / superseded
    updated: str = ""

    def fingerprint(self) -> str:
        normalized = " ".join(self.text.lower().split())
        return hashlib.blake2b((self.kind + "|" + normalized).encode("utf-8"), digest_size=12).hexdigest()


@dataclass
class OpenLoop:
    id: str
    text: str
    due: str | None       # YYYY-MM-DD
    status: str = "open"  # open / asked / done / dropped
    created: str = ""
    asked_at: str = ""

    def is_due(self, today: date) -> bool:
        if self.status != "open" or not self.due:
            return False
        try:
            return date.fromisoformat(self.due) <= today
        except ValueError:
            return False


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
