"""逐句输出协议。

模型每行一句：

    [高兴] おはよう、主人。|早上好，主人。
    [开心] うふふ、そうだな。|呵呵，是啊。| laugh

规则：
* 情绪标签可省略，省略时按 neutral 处理；
* 情绪允许中文别名（高兴/害羞/无奈……），统一归一化成英文；
* `|` 前是日文（用于 TTS），中间是中文（用于字幕），最后一段是可选的音效标签；
* 音效标签只允许小写字母/下划线（laugh / cry / scream …），不写就留空；
* 无法解析的行直接丢弃，不影响其它句子。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

EMOTIONS = (
    "neutral",
    "happy",
    "sad",
    "angry",
    "surprised",
    "bashful",
    "flustered",
    "puzzled",
    "kittenish",
    "yielding",
)

_ALIASES = {
    "neutral": "neutral", "平静": "neutral", "中性": "neutral", "normal": "neutral",
    "happy": "happy", "高兴": "happy", "开心": "happy", "快乐": "happy", "smile": "happy",
    "sad": "sad", "难过": "sad", "悲伤": "sad", "伤心": "sad", "cry": "sad",
    "angry": "angry", "生气": "angry", "愤怒": "angry",
    "surprised": "surprised", "惊讶": "surprised", "惊喜": "surprised", "surprise": "surprised",
    "bashful": "bashful", "害羞": "bashful", "脸红": "bashful", "不好意思": "bashful", "shy": "bashful",
    "flustered": "flustered", "慌张": "flustered", "慌乱": "flustered", "手足无措": "flustered",
    "puzzled": "puzzled", "困惑": "puzzled", "疑惑": "puzzled", "不解": "puzzled",
    "kittenish": "kittenish", "撒娇": "kittenish", "黏人": "kittenish", "讨好": "kittenish",
    "yielding": "yielding", "无奈": "yielding", "叹气": "yielding", "拿你没办法": "yielding",
    # 旧标签兼容：温柔系并入 bashful
    "warm": "bashful", "温柔": "bashful", "温暖": "bashful", "comfort": "bashful",
}

_TAG = re.compile(r"^[\[【]\s*(?P<emo>[^\]】]{1,24})\s*[\]】]\s*(?P<body>.+)$")
_STAGE = re.compile(r"^[（(][^（()）]{1,40}[)）]\s*")
_PIPE = re.compile(r"\s*[|｜]\s*")
_SOUND = re.compile(r"^[a-z_]{1,20}$")


@dataclass(frozen=True)
class Sentence:
    emotion: str
    ja: str
    zh: str
    sound: str = ""


def normalize_emotion(raw: str) -> str:
    key = raw.strip().lower()
    return _ALIASES.get(key, "neutral")


def strip_stage(text: str) -> str:
    """去掉句首的舞台说明，例如「（微笑）今天也辛苦了」。"""

    stripped = text.strip()
    while True:
        match = _STAGE.match(stripped)
        if not match:
            return stripped
        stripped = stripped[match.end():].strip()


def parse_line(line: str) -> Sentence | None:
    line = line.strip()
    if not line:
        return None

    emotion = "neutral"
    match = _TAG.match(line)
    if match:
        emotion = normalize_emotion(match.group("emo"))
        line = match.group("body").strip()

    parts = _PIPE.split(line, maxsplit=2)
    ja = strip_stage(parts[0])
    zh = strip_stage(parts[1]) if len(parts) > 1 else ""
    sound = parts[2].strip().lower() if len(parts) > 2 else ""
    if sound and not _SOUND.match(sound):
        sound = ""
    if not ja:
        return None
    return Sentence(emotion=emotion, ja=ja, zh=zh, sound=sound)


def parse_reply(text: str) -> list[Sentence]:
    sentences: list[Sentence] = []
    for line in text.splitlines():
        sentence = parse_line(line)
        if sentence is not None:
            sentences.append(sentence)
    return sentences
