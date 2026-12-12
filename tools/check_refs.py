#!/usr/bin/env python3
"""检查情绪参考音是否符合 docs/refs.md 的规范。

用法：
    python tools/check_refs.py refs
    python tools/check_refs.py refs --manifest refs/manifest.json
    python tools/check_refs.py refs --write-template
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import wave
from array import array
from pathlib import Path

EMOTIONS = {
    "neutral", "happy", "sad", "angry", "surprised",
    "bashful", "flustered", "puzzled", "kittenish", "yielding",
}
MIN_SECONDS, MAX_SECONDS = 3.0, 10.0
RECOMMENDED_SECONDS = 8.0
SHORT_SECONDS = 3.5
TARGET_RATE = 32000
PEAK_MIN_DBFS, PEAK_MAX_DBFS = -6.0, -1.0
MAX_CLIP_RATIO = 0.001
MAX_SILENCE_RATIO = 0.6


def analyze(path: Path) -> dict:
    try:
        with wave.open(str(path), "rb") as handle:
            channels = handle.getnchannels()
            width = handle.getsampwidth()
            rate = handle.getframerate()
            frames = handle.getnframes()
            raw = handle.readframes(frames)
    except (wave.Error, EOFError) as exc:
        return {"error": f"无法读取（{exc}）"}

    if width != 2:
        return {"error": f"需要 16-bit PCM，当前 {width * 8}-bit"}

    samples = array("h")
    samples.frombytes(raw)
    if sys.byteorder == "big":
        samples.byteswap()
    if channels > 1:
        samples = samples[::channels]

    total = len(samples) or 1
    peak = max((abs(value) for value in samples), default=0) / 32768
    rms = math.sqrt(sum(value * value for value in samples) / total) / 32768
    clipped = sum(1 for value in samples if abs(value) >= 32767) / total
    silent = sum(1 for value in samples if abs(value) < 327) / total

    return {
        "channels": channels,
        "rate": rate,
        "duration": frames / rate if rate else 0.0,
        "peak": peak,
        "peak_dbfs": 20 * math.log10(peak) if peak > 0 else -120.0,
        "rms_dbfs": 20 * math.log10(rms) if rms > 0 else -120.0,
        "clipped": clipped,
        "silent": silent,
    }


def check(path: Path) -> tuple[list[str], list[str]]:
    """返回 (错误, 警告)。"""

    info = analyze(path)
    if "error" in info:
        return [info["error"]], []

    errors: list[str] = []
    warnings: list[str] = []
    if info["channels"] != 1:
        errors.append(f"不是单声道（{info['channels']} 声道）")
    if info["rate"] != TARGET_RATE:
        errors.append(f"采样率应为 {TARGET_RATE}Hz（当前 {info['rate']}Hz）")
    if info["duration"] < MIN_SECONDS or info["duration"] > MAX_SECONDS:
        errors.append(f"时长 {info['duration']:.2f}s 不在 {MIN_SECONDS:g}–{MAX_SECONDS:g}s")
    elif info["duration"] < SHORT_SECONDS:
        warnings.append(f"时长 {info['duration']:.2f}s 偏短，音色和情绪会不稳，建议 4–8s")
    elif info["duration"] > RECOMMENDED_SECONDS:
        warnings.append(f"时长 {info['duration']:.2f}s 偏长，首句合成会更慢")
    if info["peak_dbfs"] > PEAK_MAX_DBFS:
        errors.append(f"峰值 {info['peak_dbfs']:.1f} dBFS 过高，接近削波")
    elif info["peak_dbfs"] < PEAK_MIN_DBFS:
        errors.append(f"峰值 {info['peak_dbfs']:.1f} dBFS 过低，建议 -6 ~ -1")
    if info["clipped"] > MAX_CLIP_RATIO:
        errors.append(f"削波比例 {info['clipped'] * 100:.2f}%")
    if info["silent"] > MAX_SILENCE_RATIO:
        warnings.append(f"静音比例 {info['silent'] * 100:.0f}% 偏高")
    return errors, warnings


def load_manifest(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"清单解析失败：{exc}")
        return {}
    items = payload.get("items", []) if isinstance(payload, dict) else []
    return {str(item.get("file", "")): item for item in items if isinstance(item, dict)}


def sfx_paths(folder: Path) -> set[Path]:
    """refs/sfx 下的音效不参与 3~10 秒的参考音检查。"""

    manifest = folder / "sfx" / "manifest.json"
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
    parser = argparse.ArgumentParser(description="检查情绪参考音")
    parser.add_argument("folder", nargs="?", default="refs", help="参考音目录（默认 refs）")
    parser.add_argument("--manifest", help="清单路径（默认 <folder>/manifest.json）")
    parser.add_argument("--write-template", action="store_true", help="清单不存在时生成模板")
    args = parser.parse_args(argv)

    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"目录不存在：{folder}")
        return 2
    manifest_path = Path(args.manifest) if args.manifest else folder / "manifest.json"

    if args.write_template and not manifest_path.exists():
        manifest_path.write_text(
            json.dumps({"voice": "murasame-v4", "items": []}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"已生成模板：{manifest_path}")

    manifest = load_manifest(manifest_path)
    excluded = sfx_paths(folder)
    all_files = sorted(path for path in folder.rglob("*.wav") if path.is_file())
    files = [path for path in all_files if path.resolve() not in excluded]
    skipped = len(all_files) - len(files)
    if not files:
        print(f"{folder} 里没有参考音 wav 文件")
        return 1

    failed = 0
    print(f"检查 {len(files)} 个文件（跳过 {skipped} 个音效）\n")
    for path in files:
        relative = path.relative_to(folder).as_posix()
        errors, warnings = check(path)
        entry = manifest.get(relative, {})
        if not entry:
            warnings.append("清单里没有这一条")
        else:
            if entry.get("emotion") not in EMOTIONS:
                errors.append(f"emotion 不合法：{entry.get('emotion')!r}")
            if not str(entry.get("text", "")).strip():
                errors.append("缺少逐字转写 text")

        info = analyze(path)
        detail = ""
        if "error" not in info:
            detail = (
                f"{info['duration']:.2f}s {info['rate']}Hz "
                f"峰值 {info['peak_dbfs']:.1f}dBFS RMS {info['rms_dbfs']:.1f}dBFS"
            )
        status = "OK  " if not errors else "FAIL"
        print(f"[{status}] {relative}  {detail}")
        for message in errors:
            print(f"        ✗ {message}")
        for message in warnings:
            print(f"        ! {message}")
        if errors:
            failed += 1

    unlisted = sorted(set(manifest) - {path.relative_to(folder).as_posix() for path in files})
    if unlisted:
        print("\n清单里有、但文件不存在：")
        for name in unlisted:
            print(f"  - {name}")
            failed += 1

    print(f"\n结果：{len(files) - failed} 通过，{failed} 个有问题")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
