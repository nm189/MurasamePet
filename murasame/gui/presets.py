"""情绪 → 表情候选（一个情绪可以有多张表情，按句随机/按音效挑选）。"""

from __future__ import annotations

import random

from ..protocol import EMOTIONS

# 标定结果（tools/preview_sheet.py 导出）：
#   exp1 闭眼笑
#   exp2 睁眼笑
#   exp3 阴影 + 笑（黑化笑，停用）
#   exp4 阴影 + 皱眉（生气）
#   exp5 阴影 + 咧嘴（黑化，停用）
#   exp6 脸红 + 张嘴（慌张/惊讶）
#   exp7 脸红 + 微笑（害羞/撒娇）
#   自制：sad / sad_cry / puzzled / yielding / laugh
# 原模型没有眼泪参数，所以"泪痕/泪笑/大哭"只能做到闭眼张嘴，做不出真泪。
EMOTION_EXPRESSIONS: dict[str, list[str | None]] = {
    "neutral": [None],
    "happy": ["exp2.exp3", "exp1.exp3", "laugh"],
    "sad": ["sad", "pitiful", "troubled", "sad_cry"],
    "angry": ["angry_soft"],
    "surprised": ["surprised_wide"],
    "bashful": ["exp7.exp3"],
    "flustered": ["exp6.exp3"],
    "puzzled": ["puzzled"],
    "kittenish": ["exp7.exp3"],
    "yielding": ["yielding", "resigned"],
}

CUSTOM_EXPRESSIONS = [
    "sad", "sad_cry", "pitiful", "troubled", "puzzled",
    "yielding", "resigned", "laugh", "angry_soft", "surprised_wide", "warm",
]
ALL_EXPRESSIONS = [f"exp{index}.exp3" for index in range(1, 8)] + CUSTOM_EXPRESSIONS


def pick_expression(
    emotion: str,
    sound: str = "",
    rng=random,
    mapping: dict[str, list[str | None]] | None = None,
) -> str | None:
    """按情绪挑一张表情；带 laugh/cry 音效时优先对应的变体。"""

    table = mapping if mapping is not None else EMOTION_EXPRESSIONS
    options = table.get(emotion)
    if not options:
        options = table.get("neutral", [None])
    if sound == "cry" and "sad_cry" in options:
        return "sad_cry"
    if sound == "laugh" and "laugh" in options:
        return "laugh"
    if sound != "cry":
        options = [name for name in options if name != "sad_cry"] or options
    return rng.choice(options)


for _emotion in EMOTIONS:
    EMOTION_EXPRESSIONS.setdefault(_emotion, [None])
