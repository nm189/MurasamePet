import unittest
from datetime import date, datetime

from murasame import time_context
from murasame.time_context import build, festivals_on, period_of


class TimeContextTest(unittest.TestCase):
    def test_periods(self):
        self.assertEqual(period_of(datetime(2026, 11, 14, 7, 59)), "早上")
        self.assertEqual(period_of(datetime(2026, 11, 14, 12, 0)), "中午")
        self.assertEqual(period_of(datetime(2026, 11, 14, 22, 59)), "晚上")
        self.assertEqual(period_of(datetime(2026, 11, 14, 2, 0)), "深夜")

    def test_solar_festival(self):
        names = [f.name for f in festivals_on(date(2026, 12, 25))]
        self.assertIn("圣诞节", names)

        names = [f.name for f in festivals_on(date(2026, 10, 31))]
        self.assertIn("万圣节", names)

    def test_range_festival(self):
        names = [f.name for f in festivals_on(date(2026, 3, 28))]
        self.assertIn("樱花季", names)

    def test_ordinary_day(self):
        self.assertEqual(festivals_on(date(2026, 11, 11)), [])

    def test_prompt_block(self):
        context = build(datetime(2026, 12, 25, 20, 30))
        block = context.prompt_block()
        self.assertIn("2026-12-25 20:30", block)
        self.assertIn("晚上", block)
        self.assertIn("圣诞节", block)

    @unittest.skipIf(time_context.LunarDate is None, "未安装 lunardate")
    def test_lunar_spring_festival(self):
        names = [f.name for f in festivals_on(date(2026, 2, 17))]
        self.assertIn("春节", names)

    @unittest.skipIf(time_context.LunarDate is None, "未安装 lunardate")
    def test_lunar_mid_autumn(self):
        day = time_context._lunar_to_solar(2026, 8, 15)
        self.assertIsNotNone(day)
        names = [f.name for f in festivals_on(day)]
        self.assertIn("中秋节", names)


if __name__ == "__main__":
    unittest.main()
