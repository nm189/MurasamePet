"""情绪参考音清单。

格式见 docs/refs.md：

    {"voice": "...", "items": [
        {"file": "happy_01.wav", "emotion": "happy", "text": "おはよう、ご主人。", "lang": "ja"}
    ]}
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ..protocol import EMOTIONS


class ManifestError(RuntimeError):
    pass


@dataclass(frozen=True)
class RefAudio:
    path: Path
    text: str
    emotion: str
    lang: str = "ja"


class RefTable:
    def __init__(self, items: dict[str, list[RefAudio]]) -> None:
        if not items:
            raise ManifestError("参考音清单为空")
        self._items = items
        self._cursor = {emotion: 0 for emotion in items}

    @classmethod
    def load(cls, path: str | Path) -> "RefTable":
        manifest = Path(path)
        if not manifest.exists():
            raise ManifestError(f"清单不存在：{manifest}")
        try:
            payload = json.loads(manifest.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ManifestError(f"清单解析失败：{exc}") from exc
        items = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(items, list) or not items:
            raise ManifestError("清单里没有 items")

        table: dict[str, list[RefAudio]] = {}
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                raise ManifestError(f"第 {index + 1} 条不是对象")
            emotion = str(item.get("emotion", "")).strip()
            if emotion not in EMOTIONS:
                raise ManifestError(f"第 {index + 1} 条 emotion 不合法：{emotion!r}")
            text = str(item.get("text", "")).strip()
            if not text:
                raise ManifestError(f"第 {index + 1} 条缺少转写 text")
            name = str(item.get("file", "")).strip()
            if not name:
                raise ManifestError(f"第 {index + 1} 条缺少 file")
            audio = (manifest.parent / name).resolve()
            if not audio.exists():
                raise ManifestError(f"参考音不存在：{audio}")
            lang = str(item.get("lang", "ja")).strip() or "ja"
            table.setdefault(emotion, []).append(RefAudio(audio, text, emotion, lang))
        return cls(table)

    def emotions(self) -> list[str]:
        return sorted(self._items)

    def all_refs(self) -> list[RefAudio]:
        return [ref for bucket in self._items.values() for ref in bucket]

    def pick(self, emotion: str, rotate: bool = True) -> RefAudio:
        key = emotion if emotion in self._items else ("neutral" if "neutral" in self._items else next(iter(self._items)))
        bucket = self._items[key]
        if not rotate:
            # 固定用第一条：服务端 prompt_cache 能一直命中，少一次参考音编码
            return bucket[0]
        index = self._cursor[key] % len(bucket)
        self._cursor[key] += 1
        return bucket[index]

    def __len__(self) -> int:
        return sum(len(bucket) for bucket in self._items.values())
