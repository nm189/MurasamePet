"""点击区域映射（按身高比例切分，不依赖模型的 hit mesh）。

从上到下：头发 / 脸 / 胸口 / 裙摆 / 腿。
比例是按 380×760 的截图量的，换构图需要重新标定。
"""

from __future__ import annotations

TAP_ZONES = (
    ("hair", 0.00, 0.17),
    ("face", 0.17, 0.31),
    ("chest", 0.31, 0.47),
    ("skirt", 0.47, 0.63),
    ("leg", 0.63, 1.01),
)

TAP_MOTION = {
    "hair": "Taphair",
    "face": "Tapface",
    "chest": "Tapxiongbu",
    "skirt": "Tapqunzi",
    "leg": "Tapleg",
}

TAP_HINT = {
    "hair": "主人摸了摸你的头。你嘴上不承认，其实很开心。",
    "face": "主人戳了戳你的脸。",
    "chest": "主人碰了碰你的胸口附近，你吓了一跳，又害羞又有点生气。",
    "skirt": "主人碰了碰你的裙角，你有点生气。",
    "leg": "主人碰了碰你的腿，你有点慌。",
}

HEAD_PAT_HINT = "主人顺着头发摸了摸你的头。你有点不好意思，但很喜欢。"


def tap_area(ratio: float) -> str:
    value = max(0.0, min(1.0, ratio))
    for name, start, end in TAP_ZONES:
        if start <= value < end:
            return name
    return "leg"
