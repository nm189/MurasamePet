"""时间与节日上下文。

* 时段：深夜 / 早上 / 上午 / 中午 / 下午 / 傍晚 / 晚上
* 节日：固定公历节日 + 日本节分/七夕/盂兰盆 + 农历节日（需要 lunardate，可选）
* 输出一段可以直接塞进 system prompt 的文本
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

try:  # 可选依赖：没有也能跑，只是农历节日缺席
    from lunardate import LunarDate
except Exception:  # pragma: no cover - 取决于环境
    LunarDate = None

PERIOD_RANGES = (
    (0, 5, "深夜"),
    (5, 9, "早上"),
    (9, 11, "上午"),
    (11, 13, "中午"),
    (13, 17, "下午"),
    (17, 19, "傍晚"),
    (19, 23, "晚上"),
    (23, 24, "深夜"),
)

SOLAR_FESTIVALS: dict[tuple[int, int], tuple[str, str]] = {
    (1, 1): ("元旦", "新的一年开始了"),
    (2, 3): ("节分", "撒豆驱鬼的日子"),
    (2, 14): ("情人节", "巧克力的日子"),
    (3, 3): ("雏祭", "女儿节"),
    (3, 14): ("白色情人节", "该回礼的日子"),
    (4, 1): ("愚人节", "可以开个小玩笑"),
    (5, 5): ("儿童节", "希望主人也保持一点童心"),
    (7, 7): ("七夕", "写短册许愿的日子"),
    (10, 1): ("国庆节", "长假开始的日子"),
    (10, 31): ("万圣节", "南瓜和糖果的日子"),
    (12, 24): ("平安夜", "街上会很热闹"),
    (12, 25): ("圣诞节", "交换礼物的日子"),
    (12, 31): ("大晦日", "一年的最后一天"),
}

# 一段时间内都算的节日
RANGE_FESTIVALS = (
    (date(2000, 3, 20), date(2000, 4, 10), "樱花季", "差不多该去看樱花了"),
    (date(2000, 8, 13), date(2000, 8, 16), "盂兰盆", "祖先回家的日子"),
)

LUNAR_FESTIVALS: dict[tuple[int, int], tuple[str, str]] = {
    (1, 1): ("春节", "农历新年"),
    (1, 15): ("元宵节", "吃汤圆、看花灯"),
    (5, 5): ("端午节", "粽子和艾草"),
    (7, 7): ("七夕（农历）", "牛郎织女相会的日子"),
    (8, 15): ("中秋节", "月亮最圆的日子"),
    (9, 9): ("重阳节", "敬老和登高"),
}


@dataclass(frozen=True)
class Festival:
    name: str
    note: str


@dataclass(frozen=True)
class TimeContext:
    now: datetime
    period: str
    festivals: tuple[Festival, ...]

    def prompt_block(self) -> str:
        weekday = "一二三四五六日"[self.now.weekday()]
        lines = [f"【时间】{self.now:%Y-%m-%d %H:%M} 星期{weekday}，{self.period}。"]
        if self.festivals:
            lines.append("【节日】" + "、".join(festival.name for festival in self.festivals))
        return "\n".join(lines)


def period_of(moment: datetime) -> str:
    for start, end, name in PERIOD_RANGES:
        if start <= moment.hour < end:
            return name
    return "深夜"


def _lunar_to_solar(year: int, month: int, day: int) -> date | None:
    if LunarDate is None:
        return None
    try:
        try:
            return LunarDate(year, month, day).to_solar_date()
        except AttributeError:  # 旧版本
            return LunarDate(year, month, day).toSolarDate()
    except Exception:
        return None


def _solar_to_lunar(day: date):
    if LunarDate is None:
        return None
    try:
        try:
            return LunarDate.from_solar_date(day.year, day.month, day.day)
        except AttributeError:  # 旧版本
            return LunarDate.fromSolarDate(day.year, day.month, day.day)
    except Exception:
        return None


def festivals_on(day: date) -> list[Festival]:
    found: list[Festival] = []

    solar = SOLAR_FESTIVALS.get((day.month, day.day))
    if solar is not None:
        found.append(Festival(*solar))

    for start, end, name, note in RANGE_FESTIVALS:
        if (start.month, start.day) <= (day.month, day.day) <= (end.month, end.day):
            found.append(Festival(name, note))

    lunar = _solar_to_lunar(day)
    if lunar is not None:
        entry = LUNAR_FESTIVALS.get((lunar.month, lunar.day))
        if entry is not None:
            found.append(Festival(*entry))
        new_year = _lunar_to_solar(lunar.year + 1, 1, 1)
        if new_year is not None and day == new_year - timedelta(days=1):
            found.append(Festival("除夕", "一年的最后一晚"))

    seen: set[str] = set()
    unique: list[Festival] = []
    for festival in found:
        if festival.name in seen:
            continue
        seen.add(festival.name)
        unique.append(festival)
    return unique


def build(moment: datetime | None = None) -> TimeContext:
    now = moment or datetime.now()
    return TimeContext(now=now, period=period_of(now), festivals=tuple(festivals_on(now.date())))


def greeting_hint(context: TimeContext) -> str:
    if context.festivals:
        names = "、".join(festival.name for festival in context.festivals)
        return f"今天是{names}。主动和主人说一句和这个日子有关的话。"
    return f"现在是{context.period}（{context.now:%H:%M}）。自然地说一句符合这个时间的问候。"
