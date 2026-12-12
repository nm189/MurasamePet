"""音效库：笑声、哭声、尖叫这类"非语言"声音不走 TTS，直接播放。

原因：纯笑声/哭声当参考音会把模型带偏（生成时乱加笑/哭），
所以它们放在 refs/sfx/ 里，由模型输出 `| laugh` 这种标签触发。
"""

from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass
from pathlib import Path

from .playback import Player, make_player

_TAG = re.compile(r"^[a-z_]{1,20}$")


class SfxError(RuntimeError):
    pass


@dataclass(frozen=True)
class SfxEntry:
    tag: str
    path: Path


class SfxBank:
    def __init__(self, entries: dict[str, SfxEntry]) -> None:
        self._entries = entries

    @classmethod
    def load(cls, manifest: str | Path) -> "SfxBank":
        path = Path(manifest)
        if not path.exists():
            raise SfxError(f"音效清单不存在：{path}")
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise SfxError(f"音效清单解析失败：{exc}") from exc

        items = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            raise SfxError("音效清单缺少 items")

        entries: dict[str, SfxEntry] = {}
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                raise SfxError(f"第 {index + 1} 条不是对象")
            tag = str(item.get("tag", "")).strip().lower()
            if not _TAG.match(tag):
                raise SfxError(f"第 {index + 1} 条 tag 不合法：{tag!r}")
            file = str(item.get("file", "")).strip()
            if not file:
                raise SfxError(f"第 {index + 1} 条缺少 file")
            audio = (path.parent / file).resolve()
            if not audio.exists():
                raise SfxError(f"音效文件不存在：{audio}")
            entries[tag] = SfxEntry(tag, audio)
        return cls(entries)

    def get(self, tag: str) -> SfxEntry | None:
        return self._entries.get(tag.strip().lower())

    def tags(self) -> list[str]:
        return sorted(self._entries)

    def __len__(self) -> int:
        return len(self._entries)


class SfxPlayer:
    def __init__(self, bank: SfxBank, player: Player | None = None) -> None:
        self.bank = bank
        self.player = player or make_player()
        self._lock = threading.Lock()

    def play(self, tag: str) -> bool:
        entry = self.bank.get(tag)
        if entry is None:
            return False
        try:
            data = entry.path.read_bytes()
        except OSError:
            return False
        thread = threading.Thread(target=self._play, args=(data,), daemon=True)
        thread.start()
        return True

    def _play(self, data: bytes) -> None:
        with self._lock:
            try:
                self.player.play(data)
            except Exception:
                pass

    def stop(self) -> None:
        try:
            self.player.stop()
        except Exception:
            pass
