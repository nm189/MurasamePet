#!/usr/bin/env python3
"""根据 refs/transcripts.tsv 重建 refs/manifest.json。

规则：
* 跳过空转写；
* 跳过被 refs/sfx/manifest.json 引用的文件（笑声/哭声/尖叫走音效，不当参考音）；
* 跳过不存在的文件和非法情绪；
* emotion 用所在文件夹名（neutral/happy/...）。

用法：
    python tools/build_manifest.py
    python tools/build_manifest.py --dry-run
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from murasame.protocol import EMOTIONS  # noqa: E402


def sfx_paths(root: Path) -> set[Path]:
    manifest = root / "sfx" / "manifest.json"
    if not manifest.exists():
        return set()
    try:
        payload = json.loads(manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return set()
    paths = set()
    for item in payload.get("items", []):
        if isinstance(item, dict) and item.get("file"):
            paths.add((manifest.parent / item["file"]).resolve())
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="重建参考音清单")
    parser.add_argument("--root", default="refs")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    root = Path(args.root)
    tsv = root / "transcripts.tsv"
    if not tsv.exists():
        print(f"找不到 {tsv}", file=sys.stderr)
        return 2

    excluded = sfx_paths(root)
    rows = list(csv.reader(tsv.read_text(encoding="utf-8").splitlines(), delimiter="\t"))
    if not rows or rows[0][:2] != ["file", "emotion"]:
        print("transcripts.tsv 格式不对（应包含 file/emotion/duration/text）", file=sys.stderr)
        return 2

    items = []
    skipped: Counter[str] = Counter()
    for row in rows[1:]:
        if len(row) < 4:
            skipped["坏行"] += 1
            continue
        relative, emotion, _duration, text = row[0], row[1], row[2], row[3].strip()
        path = (root / relative).resolve()
        if not text:
            skipped["空转写"] += 1
            continue
        if path in excluded:
            skipped["音效"] += 1
            continue
        if emotion not in EMOTIONS:
            skipped[f"未知情绪:{emotion}"] += 1
            continue
        if not path.exists():
            skipped["文件缺失"] += 1
            continue
        items.append({"file": relative, "emotion": emotion, "text": text, "lang": "ja"})

    counts = Counter(item["emotion"] for item in items)
    print("纳入：", dict(sorted(counts.items())))
    if skipped:
        print("跳过：", dict(skipped))
    print(f"合计 {len(items)} 条")

    if args.dry_run:
        return 0

    manifest = {"voice": "murasame-v4", "items": items}
    (root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"已写入 {root / 'manifest.json'}")
    return 1 if skipped.get("空转写") else 0


if __name__ == "__main__":
    raise SystemExit(main())
