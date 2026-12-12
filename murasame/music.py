"""歌曲发现、LRC 解析和 ffmpeg 转码。"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

AUDIO_EXTS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac"}
CACHE_DIR_NAME = ".cache"

_TIMESTAMP = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")


class MusicError(RuntimeError):
    pass


@dataclass(frozen=True)
class Song:
    path: Path
    title: str
    artist: str = ""
    lrc: Path | None = None

    def display(self) -> str:
        return f"{self.title} — {self.artist}" if self.artist else self.title


def _split_title(stem: str) -> tuple[str, str]:
    """支持「歌手 - 歌名」命名；否则整个当歌名。"""

    if " - " in stem:
        artist, title = stem.split(" - ", 1)
        return title.strip(), artist.strip()
    return stem.strip(), ""


def discover(directory: Path) -> list[Song]:
    root = Path(directory)
    if not root.exists():
        return []
    songs: list[Song] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or CACHE_DIR_NAME in path.parts:
            continue
        if path.suffix.lower() not in AUDIO_EXTS:
            continue
        title, artist = _split_title(path.stem)
        lrc = path.with_suffix(".lrc")
        songs.append(Song(path=path, title=title, artist=artist, lrc=lrc if lrc.exists() else None))
    return songs


def parse_lrc(text: str) -> list[tuple[float, str]]:
    entries: list[tuple[float, str]] = []
    for raw in text.splitlines():
        stamps = _TIMESTAMP.findall(raw)
        if not stamps:
            continue
        content = _TIMESTAMP.sub("", raw).strip()
        for minutes, seconds in stamps:
            entries.append((int(minutes) * 60 + float(seconds), content))
    entries.sort(key=lambda item: item[0])
    return entries


def load_lyrics(song: Song) -> list[tuple[float, str]]:
    if song.lrc is None or not song.lrc.exists():
        return []
    try:
        return parse_lrc(song.lrc.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return []


def to_wav(song: Song, cache_dir: Path | None = None) -> Path:
    """统一转成 44.1k 双声道 16-bit WAV（winsound 只认 PCM）。"""

    source = song.path
    cache = Path(cache_dir) if cache_dir is not None else source.parent / CACHE_DIR_NAME
    cache.mkdir(parents=True, exist_ok=True)
    stamp = int(source.stat().st_mtime)
    target = cache / f"{source.stem}-{stamp}.wav"
    if target.exists():
        return target

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        if source.suffix.lower() == ".wav":
            return source
        raise MusicError("找不到 ffmpeg，无法转换非 wav 音频")

    result = subprocess.run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(source), "-ac", "2", "-ar", "44100", "-sample_fmt", "s16", str(target),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0 or not target.exists():
        detail = (result.stderr or "").strip().splitlines()
        raise MusicError(f"音频转换失败：{detail[-1] if detail else '未知错误'}")
    return target
