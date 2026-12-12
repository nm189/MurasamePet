#!/usr/bin/env python3
"""在 GPT-SoVITS 的运行时里转写一段 wav（faster-whisper）。

用法：
    runtime\\python.exe tools\\transcribe_once.py <wav> <model_dir> [language]
"""

from __future__ import annotations

import sys
from pathlib import Path

from faster_whisper import WhisperModel


def main() -> int:
    if len(sys.argv) < 3:
        print("usage: transcribe_once.py <wav> <model_dir> [language]", file=sys.stderr)
        return 2
    wav = str(Path(sys.argv[1]).resolve())
    model_dir = str(Path(sys.argv[2]).resolve())
    language = sys.argv[3] if len(sys.argv) > 3 else "ja"

    model = WhisperModel(model_dir, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(
        wav,
        language=language,
        vad_filter=True,
        beam_size=1,
        best_of=1,
    )
    print("".join(segment.text for segment in segments).strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
