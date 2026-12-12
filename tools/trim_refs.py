#!/usr/bin/env python3
"""剪掉参考音开头/结尾的静音（保留中间停顿）。

* 只处理 32 kHz / 16-bit 的 wav；
* 原文件备份到 refs_before_trim/；
* 阈值 -45 dB，剪完在结尾补 50ms 静音，避免尾音被切得太硬。

用法：
    python tools/trim_refs.py
    python tools/trim_refs.py --dry-run
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import wave
from pathlib import Path

FILTER = (
    "silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB:detection=peak,"
    "areverse,"
    "silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB:detection=peak,"
    "areverse,"
    "apad=pad_dur=0.05"
)

# GPT-SoVITS 要求参考音至少 3 秒，剪完不足 3 秒就保留原文件
MIN_KEEP = 3.0


def duration(path: Path) -> float:
    with wave.open(str(path), "rb") as handle:
        return handle.getnframes() / handle.getframerate()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="剪掉参考音头尾静音")
    parser.add_argument("--root", default="refs")
    parser.add_argument("--backup", default="refs_before_trim")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    root = Path(args.root)
    files = sorted(root.rglob("*.wav"))
    if not files:
        print(f"{root} 下没有 wav", file=sys.stderr)
        return 2

    if args.dry_run:
        print(f"将处理 {len(files)} 个文件（头尾静音 > -45 dB 的部分）")
        return 0

    backup_root = Path(args.backup)
    changed = 0
    for path in files:
        relative = path.relative_to(root)
        backup = backup_root / relative
        backup.parent.mkdir(parents=True, exist_ok=True)
        if not backup.exists():
            shutil.copy2(path, backup)

        before = duration(path)
        tmp = path.with_name(path.stem + ".__trim.wav")
        try:
            subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-i", str(path), "-af", FILTER,
                    "-ac", "1", "-ar", "32000", "-sample_fmt", "s16", str(tmp),
                ],
                check=True,
            )
        except FileNotFoundError:
            raise SystemExit("找不到 ffmpeg")
        except subprocess.CalledProcessError as exc:
            raise SystemExit(f"处理失败：{path}（{exc}）")

        after = duration(tmp)
        if after < MIN_KEEP:
            tmp.unlink(missing_ok=True)
            print(f"跳过（剪完不足 {MIN_KEEP:g}s）：{relative.as_posix()}")
            continue
        tmp.replace(path)
        if before - after > 0.05:
            changed += 1
            print(f"{relative.as_posix()}  {before:.2f}s -> {after:.2f}s")

    print(f"完成：{changed} 个文件剪短，原文件在 {backup_root}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
