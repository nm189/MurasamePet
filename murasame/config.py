"""配置加载。

配置来自项目根目录的 config.toml（可用环境变量 MURASAME_CONFIG 覆盖），
所有相对路径都相对于配置文件所在目录解析。
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent


@dataclass(frozen=True)
class LLMSettings:
    provider: str = "deepseek"
    model: str = "deepseek-chat"
    base_url: str = "https://api.deepseek.com"
    api_key_env: str = "DEEPSEEK_API_KEY"
    temperature: float = 0.8
    max_tokens: int = 400
    timeout: float = 60.0


@dataclass(frozen=True)
class MemorySettings:
    data_dir: Path = PROJECT_ROOT / "data"
    hot_days: int = 7
    archive_days: int = 90
    encrypt: bool = False
    consolidate_every_turns: int = 8
    consolidate_idle_minutes: int = 3
    consolidate_on_exit: bool = True
    consolidate_on_start: bool = True
    consolidate_max_days: int = 3


@dataclass(frozen=True)
class ProactiveSettings:
    enabled: bool = True
    # 1 冷淡 / 2 克制 / 3 正常 / 4 黏人 / 5 很黏
    eagerness: int = 3
    active_start: int = 8
    active_end: int = 23

    def idle_range(self) -> tuple[int, int]:
        """空闲多久后主动搭话（秒，随机区间）。"""

        return {
            1: (30 * 60, 60 * 60),
            2: (15 * 60, 30 * 60),
            3: (5 * 60, 15 * 60),
            4: (2 * 60, 5 * 60),
            5: (30, 2 * 60),
        }.get(self.eagerness, (5 * 60, 15 * 60))

    def cooldown_range(self) -> tuple[int, int]:
        """两次主动搭话之间至少隔多久（秒，随机区间）。"""

        return {
            1: (60 * 60, 120 * 60),
            2: (30 * 60, 60 * 60),
            3: (15 * 60, 30 * 60),
            4: (5 * 60, 15 * 60),
            5: (30, 3 * 60),
        }.get(self.eagerness, (15 * 60, 30 * 60))


@dataclass(frozen=True)
class AsrSettings:
    enabled: bool = True
    python: Path = Path(r"D:\GPT-SoVITS-v2pro-20250604\GPT-SoVITS-v2pro-20250604\runtime\python.exe")
    model: Path = Path(r"D:\GPT-SoVITS-v2pro-20250604\GPT-SoVITS-v2pro-20250604\tools\asr\models\faster-whisper-large-v3-turbo")
    language: str = "ja"


@dataclass(frozen=True)
class MusicSettings:
    directory: Path = PROJECT_ROOT / "music"


@dataclass(frozen=True)
class DesktopSettings:
    enabled: bool = True
    max_title: int = 80


@dataclass(frozen=True)
class TTSSettings:
    enabled: bool = False
    base_url: str = "http://127.0.0.1:9880"
    manifest: Path = PROJECT_ROOT / "refs" / "manifest.json"
    timeout: float = 90.0
    play: bool = True
    sample_steps: int = 32
    warmup: bool = True
    mouth_delay_ms: int = 90
    text_split: str = "cut5"
    rotate_refs: bool = False


@dataclass(frozen=True)
class UISettings:
    model: Path = PROJECT_ROOT / "assets" / "murasame" / "Murasame.model3.json"
    width: int = 380
    height: int = 760
    always_on_top: bool = True
    bubble_ms: int = 6000
    idle_actions: bool = True
    scale: float = 1.0
    outfit: str = "school"


@dataclass(frozen=True)
class Settings:
    name: str = "丛雨"
    persona_path: Path = PROJECT_ROOT / "prompts" / "persona.txt"
    llm: LLMSettings = field(default_factory=LLMSettings)
    memory: MemorySettings = field(default_factory=MemorySettings)
    proactive: ProactiveSettings = field(default_factory=ProactiveSettings)
    desktop: DesktopSettings = field(default_factory=DesktopSettings)
    music: MusicSettings = field(default_factory=MusicSettings)
    asr: AsrSettings = field(default_factory=AsrSettings)
    tts: TTSSettings = field(default_factory=TTSSettings)
    ui: UISettings = field(default_factory=UISettings)


def _resolve(base: Path, value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else (base / path).resolve()


def _pick(cls: type, raw: dict) -> dict:
    return {key: value for key, value in raw.items() if key in cls.__dataclass_fields__}


def config_path() -> Path:
    return Path(os.environ.get("MURASAME_CONFIG") or PROJECT_ROOT / "config.toml")


def load_settings(path: str | os.PathLike[str] | None = None) -> Settings:
    """读取配置；文件不存在时返回默认值（方便首次运行）。"""

    config_path_ = Path(path) if path is not None else config_path()
    raw: dict = {}
    if config_path_.exists():
        with config_path_.open("rb") as handle:
            raw = tomllib.load(handle)
    base = config_path_.parent

    app = raw.get("app", {})
    llm = LLMSettings(**_pick(LLMSettings, raw.get("llm", {})))

    memory_raw = dict(raw.get("memory", {}))
    if "data_dir" in memory_raw:
        memory_raw["data_dir"] = _resolve(base, str(memory_raw["data_dir"]))
    memory = MemorySettings(**_pick(MemorySettings, memory_raw))
    if memory.hot_days <= 0:
        raise ValueError("memory.hot_days 必须大于 0")
    if memory.archive_days < memory.hot_days:
        raise ValueError("memory.archive_days 不能小于 memory.hot_days")
    if memory.consolidate_every_turns <= 0:
        raise ValueError("memory.consolidate_every_turns 必须大于 0")
    if memory.consolidate_idle_minutes <= 0:
        raise ValueError("memory.consolidate_idle_minutes 必须大于 0")
    if memory.consolidate_max_days <= 0:
        raise ValueError("memory.consolidate_max_days 必须大于 0")

    desktop = DesktopSettings(**_pick(DesktopSettings, raw.get("desktop", {})))
    if desktop.max_title <= 0:
        raise ValueError("desktop.max_title 必须大于 0")

    proactive = ProactiveSettings(**_pick(ProactiveSettings, raw.get("proactive", {})))
    if not 1 <= proactive.eagerness <= 5:
        raise ValueError("proactive.eagerness 必须在 1-5 之间")
    if not 0 <= proactive.active_start <= 23 or not 0 <= proactive.active_end <= 23:
        raise ValueError("proactive 的小时必须在 0-23 之间")

    music_raw = dict(raw.get("music", {}))
    if "directory" in music_raw:
        music_raw["directory"] = _resolve(base, str(music_raw["directory"]))
    music = MusicSettings(**_pick(MusicSettings, music_raw))

    asr_raw = dict(raw.get("asr", {}))
    for key in ("python", "model"):
        if key in asr_raw:
            asr_raw[key] = _resolve(base, str(asr_raw[key]))
    asr = AsrSettings(**_pick(AsrSettings, asr_raw))

    tts_raw = dict(raw.get("tts", {}))
    if "manifest" in tts_raw:
        tts_raw["manifest"] = _resolve(base, str(tts_raw["manifest"]))
    tts = TTSSettings(**_pick(TTSSettings, tts_raw))

    ui_raw = dict(raw.get("ui", {}))
    if "model" in ui_raw:
        ui_raw["model"] = _resolve(base, str(ui_raw["model"]))
    ui = UISettings(**_pick(UISettings, ui_raw))
    if ui.width <= 0 or ui.height <= 0:
        raise ValueError("ui.width / ui.height 必须大于 0")
    if not 0.4 <= ui.scale <= 2.0:
        raise ValueError("ui.scale 必须在 0.4 - 2.0 之间")

    persona = _resolve(base, str(app.get("persona", "prompts/persona.txt")))

    return Settings(
        name=str(app.get("name", "丛雨")),
        persona_path=persona,
        llm=llm,
        memory=memory,
        proactive=proactive,
        desktop=desktop,
        music=music,
        asr=asr,
        tts=tts,
        ui=ui,
    )
