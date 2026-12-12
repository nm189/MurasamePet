#!/usr/bin/env python3
"""批量转写参考音（需要 faster-whisper，在 GPT-SoVITS 环境里运行）。

用法：
    python tools/transcribe_refs.py \
        --model D:/GPT-SoVITS.../tools/asr/models/faster-whisper-large-v3-turbo \
        --root refs --out refs/transcripts.tsv

输出 TSV：file / emotion / duration / text，方便逐行修改。
"""

from __future__ import annotations

import argparse
import sys
import wave
from pathlib import Path


def duration_of(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as handle:
            return handle.getnframes() / handle.getframerate()
    except Exception:
        return 0.0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="批量转写参考音")
    parser.add_argument("--model", required=True, help="faster-whisper 模型目录")
    parser.add_argument("--root", default="refs", help="参考音根目录")
    parser.add_argument("--out", default="refs/transcripts.tsv", help="输出 TSV")
    parser.add_argument("--language", default="ja")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--compute", default="int8")
    parser.add_argument("--prompt", default="我輩、ご主人、叢雨、叢雨丸。")
    args = parser.parse_args(argv)

    from faster_whisper import WhisperModel

    root = Path(args.root)
    files = sorted(root.rglob("*.wav"))
    if not files:
        print(f"{root} 下没有 wav", file=sys.stderr)
        return 2

    model = WhisperModel(args.model, device=args.device, compute_type=args.compute)
    rows: list[tuple[str, str, str, str]] = []
    for path in files:
        relative = path.relative_to(root).as_posix()
        try:
            segments, _info = model.transcribe(
                str(path),
                language=args.language,
                beam_size=5,
                vad_filter=True,
                initial_prompt=args.prompt or None,
            )
            text = "".join(segment.text for segment in segments).strip()
        except Exception as exc:  # 单条失败不影响其它
            text = f"__ERROR__ {exc}"
        text = text.replace("\t", " ").replace("\n", " ")
        rows.append((relative, path.parent.name, f"{duration_of(path):.2f}", text))
        print(f"{relative}\t{text}", flush=True)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as handle:
        handle.write("file\temotion\tduration\ttext\n")
        for row in rows:
            handle.write("\t".join(row) + "\n")
    print(f"\n写入 {out}（{len(rows)} 条）", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
