"""按行更新 config.toml，尽量保留注释和原有顺序。

只处理顶层 [section] 和 section 里的 key = value，够用且不会把文件重排。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

_HEADER = re.compile(r"^\s*\[([^\]]+)\]\s*$")
_KEY = re.compile(r"^(\s*)([A-Za-z0-9_-]+)(\s*=\s*)(.*)$")


def _format(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, float):
        return repr(value)
    return str(value)


def _set_key(body: list[str], key: str, value) -> None:
    for index, line in enumerate(body):
        match = _KEY.match(line)
        if match and match.group(2) == key:
            body[index] = f"{match.group(1)}{key}{match.group(3)}{_format(value)}"
            return
    insert = len(body)
    while insert > 0 and not body[insert - 1].strip():
        insert -= 1
    body.insert(insert, f"{key} = {_format(value)}")


def update_text(text: str, updates: dict[tuple[str, str], object]) -> str:
    preamble: list[str] = []
    sections: list[list] = []  # [name, body]
    current: list | None = None
    for line in text.splitlines():
        match = _HEADER.match(line)
        if match:
            current = [match.group(1).strip(), []]
            sections.append(current)
        elif current is None:
            preamble.append(line)
        else:
            current[1].append(line)

    index = {name: body for name, body in sections}
    for (section, key), value in updates.items():
        if not section:
            _set_key(preamble, key, value)
            continue
        if section not in index:
            body: list[str] = []
            sections.append([section, body])
            index[section] = body
        _set_key(index[section], key, value)

    out = list(preamble)
    for name, body in sections:
        out.append(f"[{name}]")
        out.extend(body)
    return "\n".join(out).rstrip("\n") + "\n"


def write(path: str | Path, updates: dict[tuple[str, str], object]) -> None:
    target = Path(path)
    text = target.read_text(encoding="utf-8") if target.exists() else ""
    target.write_text(update_text(text, updates), encoding="utf-8")
