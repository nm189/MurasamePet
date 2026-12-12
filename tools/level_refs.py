#!/usr/bin/env python3
"""把过轻/过响的参考音统一到峰值 -3 dBFS。

* 只处理 32 kHz / 16-bit 的 wav；
* 原文件备份到 refs_before_level/；
* 不做压缩/限幅，只做线性增益。

用法：
    python tools/level_refs.py
    python tools/level_refs.py --dry-run
"""

from __future__ import annotations

import argparse
import math
import shutil
import subprocess
import sys
import wave
from array import array
from pathlib import Path

TARGET_DBFS = -3.0
LOW_DBFS = -6.0
HIGH_DBFS = -1.0


def peak_dbfs(path: Path) -> float:
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        raw = handle.readframes(handle.getnframes())
    if width != 2:
        raise ValueError("not 16-bit")
    samples = array("h")
    samples.frombytes(raw)
    if sys.byteorder == "big":
        samples.byteswap()
    if channels > 1:
        samples = samples[::channels]
    peak = max((abs(value) for value in samples), default=0) / 32768
    return 20 * math.log10(peak) if peak > 0 else -120.0


def apply_gain(path: Path, gain_db: float, backup_root: Path, root: Path) -> None:
    relative = path.relative_to(root)
    backup = backup_root / relative
    backup.parent.mkdir(parents=True, exist_ok=True)
    if not backup.exists():
        shutil.copy2(path, backup)
    tmp = path.with_name(path.stem + ".__level.wav")
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(path), "-af", f"volume={gain_db:.2f}dB",
            "-ac", "1", "-ar", "32000", "-sample_fmt", "s16", str(tmp),
        ],
        check=True,
    )
    tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="参考音电平归一")
    parser.add_argument("--root", default="refs")
    parser.add_argument("--backup", default="refs_before_level")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    root = Path(args.root)
    files = sorted(root.rglob("*.wav"))
    if not files:
        print(f"{root} 下没有 wav", file=sys.stderr)
        return 2

    todo = []
    for path in files:
        try:
            peak = peak_dbfs(path)
        except Exception:
            continue
        if peak <= -120:
            continue
        if peak < LOW_DBFS or peak > HIGH_DBFS:
            todo.append((path, peak, TARGET_DBFS - peak))

    if not todo:
        print("电平都在 -6 ~ -1 dBFS 之间，无需处理")
        return 0

    print(f"需要调整 {len(todo)} / {len(files)} 个文件：")
    for path, peak, gain in todo:
        print(f"  {path.relative_to(root).as_posix()}  峰值 {peak:.1f} dBFS  增益 {gain:+.1f} dB")
    if args.dry_run:
        return 0

    backup_root = Path(args.backup)
    for path, _, gain in todo:
        apply_gain(path, gain, backup_root, root)
    print(f"完成，原文件备份在 {backup_root}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
