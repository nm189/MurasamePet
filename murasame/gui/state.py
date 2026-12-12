"""窗口位置等 UI 状态的持久化。"""

from __future__ import annotations

import json
from pathlib import Path


def _path(root: str | Path) -> Path:
    return Path(root) / "ui_state.json"


def load_position(root: str | Path) -> tuple[int, int] | None:
    path = _path(root)
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        x, y = int(payload["x"]), int(payload["y"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return x, y


def save_position(root: str | Path, x: int, y: int) -> None:
    path = _path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"x": int(x), "y": int(y)}
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
