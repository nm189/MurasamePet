#!/usr/bin/env python3
"""把参考音统一成 32 kHz / 16-bit / 单声道。

双声道文件会先备份到 refs_original/，再原地转换；单声道文件不动。

用法：
    python tools/normalize_refs.py
    python tools/normalize_refs.py --dry-run
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import wave
from pathlib import Path


def info(path: Path) -> tuple[int, int]:
    with wave.open(str(path), "rb") as handle:
        return handle.getnchannels(), handle.getframerate()


def convert(path: Path, backup_root: Path, root: Path) -> None:
    relative = path.relative_to(root)
    backup = backup_root / relative
    backup.parent.mkdir(parents=True, exist_ok=True)
    if not backup.exists():
        shutil.copy2(path, backup)
    tmp = path.with_name(path.stem + ".__mono.wav")
    try:
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(path), "-ac", "1", "-ar", "32000", "-sample_fmt", "s16", str(tmp),
            ],
            check=True,
        )
    except FileNotFoundError:
        raise SystemExit("找不到 ffmpeg，请先装好或加入 PATH")
    except subprocess.CalledProcessError as exc:
        raise SystemExit(f"转换失败：{path}（{exc}）")
    tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="参考音转单声道")
    parser.add_argument("--root", default="refs")
    parser.add_argument("--backup", default="refs_original")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    root = Path(args.root)
    files = sorted(root.rglob("*.wav"))
    if not files:
        print(f"{root} 下没有 wav", file=sys.stderr)
        return 2

    todo = []
    for path in files:
        channels, rate = info(path)
        if channels > 1 or rate != 32000:
            todo.append((path, channels, rate))

    if not todo:
        print("全部已经是 32 kHz 单声道，无需处理")
        return 0

    print(f"需要处理 {len(todo)} / {len(files)} 个文件：")
    for path, channels, rate in todo:
        print(f"  {path.relative_to(root).as_posix()}  {channels}ch {rate}Hz")
    if args.dry_run:
        return 0

    backup_root = Path(args.backup)
    for path, _, _ in todo:
        convert(path, backup_root, root)
    print(f"完成，原文件备份在 {backup_root}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
