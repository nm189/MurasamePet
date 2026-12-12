"""记忆存储。

布局（data_dir 下）：

    raw/YYYY-MM-DD.jsonl   当天原文，只追加；7 天后压缩，90 天后删除
    longterm.jsonl         长期记忆（带来源、可更新、可删除）
    open_loops.json        未完事项（到期主动追问）
    summary/YYYY-MM-DD.md  当天摘要（人可读）
    state.json             整理进度，保证重复运行不重复写入

开启 encrypt 后所有文件都会用 Windows DPAPI 加密（换机不可解密）。
"""

from __future__ import annotations

import gzip
import json
import os
import threading
import uuid
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path

from ..config import MemorySettings
from . import crypto
from .models import MemoryRecord, OpenLoop, RawMessage, now_iso


class MemoryStore:
    def __init__(self, settings: MemorySettings) -> None:
        self.settings = settings
        self.root = Path(settings.data_dir)
        self.raw_dir = self.root / "raw"
        self.summary_dir = self.root / "summary"
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.summary_dir.mkdir(parents=True, exist_ok=True)
        self.longterm_path = self.root / "longterm.jsonl"
        self.loops_path = self.root / "open_loops.json"
        self.state_path = self.root / "state.json"
        self._lock = threading.RLock()

    # ------------------------------------------------------------------ 读写
    def _write_bytes(self, path: Path, data: bytes) -> None:
        if self.settings.encrypt:
            data = crypto.MAGIC + crypto.protect(data)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)

    def _read_bytes(self, path: Path) -> bytes:
        data = path.read_bytes()
        if data.startswith(crypto.MAGIC):
            return crypto.unprotect(data[len(crypto.MAGIC):])
        return data

    def _read_text(self, path: Path) -> str:
        return self._read_bytes(path).decode("utf-8") if path.exists() else ""

    def _write_text(self, path: Path, text: str) -> None:
        self._write_bytes(path, text.encode("utf-8"))

    # ------------------------------------------------------------------ 原文
    def _raw_path(self, day: str) -> Path:
        return self.raw_dir / f"{day}.jsonl"

    def append_message(self, role: str, text: str, ts: str | None = None) -> RawMessage:
        with self._lock:
            stamp = ts or now_iso()
            day = stamp[:10]
            message = RawMessage(id=uuid.uuid4().hex[:16], ts=stamp, role=role, text=text)
            path = self._raw_path(day)
            lines = self._read_text(path).splitlines()
            lines.append(json.dumps(asdict(message), ensure_ascii=False))
            self._write_text(path, "\n".join(lines) + "\n")
            return message

    def read_day(self, day: str) -> list[RawMessage]:
        messages: list[RawMessage] = []
        paths = [self.raw_dir / f"{day}.jsonl.gz", self._raw_path(day)]
        for path in paths:
            if not path.exists():
                continue
            try:
                if path.suffix == ".gz":
                    with gzip.open(path, "rb") as handle:
                        data = handle.read()
                    if data.startswith(crypto.MAGIC):
                        data = crypto.unprotect(data[len(crypto.MAGIC):])
                    text = data.decode("utf-8")
                else:
                    text = self._read_text(path)
            except (OSError, UnicodeDecodeError):
                continue
            for line in text.splitlines():
                try:
                    payload = json.loads(line)
                    messages.append(RawMessage(**payload))
                except (json.JSONDecodeError, TypeError):
                    continue
        return messages

    def days(self) -> list[str]:
        names = {path.stem for path in self.raw_dir.glob("*.jsonl")}
        names.update(path.name[: -len(".jsonl.gz")] for path in self.raw_dir.glob("*.jsonl.gz"))
        return sorted(names)

    def recent_messages(self, limit: int = 40) -> list[RawMessage]:
        collected: list[RawMessage] = []
        for day in reversed(self.days()):
            collected = self.read_day(day) + collected
            if len(collected) >= limit:
                break
        return collected[-limit:]

    # ------------------------------------------------------------------ 长期记忆
    def longterm(self) -> list[MemoryRecord]:
        path = self.longterm_path
        if not path.exists():
            return []
        records: list[MemoryRecord] = []
        for line in self._read_text(path).splitlines():
            try:
                payload = json.loads(line)
                records.append(MemoryRecord(**payload))
            except (json.JSONDecodeError, TypeError):
                continue
        return records

    def _write_longterm(self, records: list[MemoryRecord]) -> None:
        lines = [json.dumps(asdict(record), ensure_ascii=False) for record in records]
        self._write_text(self.longterm_path, "\n".join(lines) + ("\n" if lines else ""))

    def upsert_records(self, records: list[MemoryRecord]) -> tuple[int, int]:
        """按指纹去重：已存在的只强化重要度，不重复写入。"""

        with self._lock:
            existing = {record.fingerprint(): record for record in self.longterm()}
            added = merged = 0
            for record in records:
                key = record.fingerprint()
                old = existing.get(key)
                if old is None:
                    existing[key] = record
                    added += 1
                else:
                    old.importance = max(old.importance, record.importance)
                    old.updated = now_iso()
                    merged += 1
            self._write_longterm(sorted(existing.values(), key=lambda item: item.date))
            return added, merged

    def forget(self, query: str) -> int:
        with self._lock:
            records = self.longterm()
            kept = [r for r in records if r.id != query and query not in r.text]
            removed = len(records) - len(kept)
            if removed:
                self._write_longterm(kept)
            return removed

    # ------------------------------------------------------------------ 未完事项
    def open_loops(self) -> list[OpenLoop]:
        if not self.loops_path.exists():
            return []
        try:
            payload = json.loads(self._read_text(self.loops_path))
        except json.JSONDecodeError:
            return []
        return [OpenLoop(**item) for item in payload if isinstance(item, dict)]

    def save_open_loops(self, loops: list[OpenLoop]) -> None:
        payload = [asdict(loop) for loop in loops]
        self._write_text(self.loops_path, json.dumps(payload, ensure_ascii=False, indent=2))

    def upsert_loops(self, loops: list[OpenLoop]) -> int:
        with self._lock:
            current = self.open_loops()
            known = {" ".join(loop.text.split()).lower() for loop in current}
            added = 0
            for loop in loops:
                key = " ".join(loop.text.split()).lower()
                if key in known:
                    continue
                current.append(loop)
                known.add(key)
                added += 1
            if added:
                self.save_open_loops(current)
            return added

    def remove_loop(self, loop_id: str) -> bool:
        with self._lock:
            loops = self.open_loops()
            kept = [loop for loop in loops if loop.id != loop_id]
            if len(kept) == len(loops):
                return False
            self.save_open_loops(kept)
            return True

    def due_loops(self, today: date | None = None) -> list[OpenLoop]:
        today = today or date.today()
        return [loop for loop in self.open_loops() if loop.is_due(today)]

    def set_loop_status(self, loop_id: str, status: str) -> bool:
        """更新单条未完事项的状态（done / dropped / open）。"""

        with self._lock:
            loops = self.open_loops()
            found = False
            for loop in loops:
                if loop.id == loop_id:
                    loop.status = status
                    if status == "asked":
                        loop.asked_at = now_iso()
                    found = True
            if found:
                self.save_open_loops(loops)
            return found

    def mark_loops_asked(self, ids: list[str]) -> int:
        """提醒过就标成 asked，不再每天重复追问。"""

        if not ids:
            return 0
        with self._lock:
            wanted = set(ids)
            loops = self.open_loops()
            changed = 0
            for loop in loops:
                if loop.id in wanted and loop.status == "open":
                    loop.status = "asked"
                    loop.asked_at = now_iso()
                    changed += 1
            if changed:
                self.save_open_loops(loops)
            return changed

    # ------------------------------------------------------------------ 摘要与进度
    def write_summary(self, day: str, markdown: str) -> Path:
        path = self.summary_dir / f"{day}.md"
        self._write_text(path, markdown)
        return path

    def read_summary(self, day: str) -> str:
        return self._read_text(self.summary_dir / f"{day}.md")

    def summary_days(self) -> list[str]:
        return sorted(path.stem for path in self.summary_dir.glob("*.md"))

    def _state(self) -> dict:
        if not self.state_path.exists():
            return {"consolidated": []}
        try:
            return json.loads(self._read_text(self.state_path))
        except json.JSONDecodeError:
            return {"consolidated": []}

    def is_consolidated(self, day: str) -> bool:
        return day in self._state().get("consolidated", [])

    def mark_consolidated(self, day: str) -> None:
        with self._lock:
            state = self._state()
            days = set(state.get("consolidated", []))
            days.add(day)
            state["consolidated"] = sorted(days)
            state["last_consolidated"] = day
            self._write_text(self.state_path, json.dumps(state, ensure_ascii=False, indent=2))

    def cursor(self, day: str) -> str:
        """返回某天已经整理到的最后一条消息 id；没有则空字符串。"""

        return str(self._state().get("cursors", {}).get(day, ""))

    def set_cursor(self, day: str, message_id: str) -> None:
        with self._lock:
            state = self._state()
            cursors = state.setdefault("cursors", {})
            cursors[day] = message_id
            self._write_text(self.state_path, json.dumps(state, ensure_ascii=False, indent=2))

    def unconsolidated_days(self) -> list[str]:
        return [day for day in self.days() if not self.is_consolidated(day)]

    # ------------------------------------------------------------------ 轮转
    def rotate(self, today: date | None = None) -> tuple[int, int]:
        """超过 hot_days 压缩，超过 archive_days 删除。返回 (压缩数, 删除数)。"""

        today = today or date.today()
        compressed = removed = 0
        with self._lock:
            for path in sorted(self.raw_dir.glob("*.jsonl*")):
                if path.name.endswith(".jsonl.gz"):
                    stem, is_archive = path.name[: -len(".jsonl.gz")], True
                elif path.name.endswith(".jsonl"):
                    stem, is_archive = path.name[: -len(".jsonl")], False
                else:
                    continue
                try:
                    day = datetime.strptime(stem, "%Y-%m-%d").date()
                except ValueError:
                    continue
                age = (today - day).days
                if age > self.settings.archive_days:
                    path.unlink(missing_ok=True)
                    removed += 1
                elif not is_archive and age > self.settings.hot_days:
                    target = path.with_name(path.name + ".gz")
                    if not target.exists():
                        with gzip.open(target, "wb") as handle:
                            handle.write(path.read_bytes())
                        path.unlink(missing_ok=True)
                        compressed += 1
                    # 已有归档时保留新的 jsonl，避免把压缩后新增的消息一起删掉
        return compressed, removed

    def stats(self) -> dict[str, int]:
        return {
            "days": len(self.days()),
            "messages": sum(len(self.read_day(day)) for day in self.days()),
            "memories": len(self.longterm()),
            "open_loops": len(self.open_loops()),
        }


def yesterday(today: date | None = None) -> str:
    return ((today or date.today()) - timedelta(days=1)).isoformat()
