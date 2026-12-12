"""三套服装的模型配置：路径、表情表、动作/眨眼能力。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..config import PROJECT_ROOT
from .presets import EMOTION_EXPRESSIONS

OUTFIT_ROOT = PROJECT_ROOT / "assets" / "outfits"


@dataclass(frozen=True)
class Outfit:
    id: str
    name: str
    model: Path
    expressions: dict[str, list[str | None]]
    motions: bool
    blink: bool
    lip_sync: bool = True


OUTFITS: dict[str, Outfit] = {
    "school": Outfit(
        id="school",
        name="校服",
        model=OUTFIT_ROOT / "school" / "Murasame.model3.json",
        expressions=EMOTION_EXPRESSIONS,
        motions=True,
        blink=True,
    ),
    "kimono": Outfit(
        id="kimono",
        name="和服",
        model=OUTFIT_ROOT / "kimono" / "Murasame.model3.json",
        expressions=EMOTION_EXPRESSIONS,
        motions=False,
        blink=True,
    ),
    "yukata": Outfit(
        id="yukata",
        name="浴衣",
        model=OUTFIT_ROOT / "yukata" / "murasame_yukata.model3.json",
        expressions=EMOTION_EXPRESSIONS,
        motions=False,
        blink=False,
    ),
}


def all_outfits() -> list[Outfit]:
    return [OUTFITS[key] for key in ("school", "kimono", "yukata")]


def get_outfit(outfit_id: str | None) -> Outfit:
    if outfit_id in OUTFITS:
        return OUTFITS[outfit_id]
    return OUTFITS["school"]
