import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from murasame.config import ProactiveSettings
from murasame.proactive import ProactiveScheduler


class ProactiveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "proactive.json"
        self.now = datetime(2026, 11, 14, 9, 0)

    def tearDown(self):
        self.tmp.cleanup()

    def scheduler(self):
        return ProactiveScheduler(self.path, clock=lambda: self.now)

    def test_first_due_is_period_greeting(self):
        prompt = self.scheduler().due(None, False)
        self.assertIsNotNone(prompt)
        assert prompt is not None
        self.assertIn("上午", prompt.text)

    def test_mark_blocks_repeat(self):
        scheduler = self.scheduler()
        prompt = scheduler.due(None, False)
        assert prompt is not None
        scheduler.mark(prompt)
        self.assertIsNone(scheduler.due(None, False))

    def test_cooldown_expires_and_period_changes(self):
        scheduler = self.scheduler()
        prompt = scheduler.due(None, False)
        assert prompt is not None
        scheduler.mark(prompt)
        self.now += timedelta(minutes=30)
        self.assertIsNone(scheduler.due(None, False))
        self.now += timedelta(hours=2)
        prompt = scheduler.due(None, False)
        self.assertIsNotNone(prompt)
        assert prompt is not None
        self.assertIn("中午", prompt.text)

    def test_festival_has_priority(self):
        self.now = datetime(2026, 12, 25, 10, 0)
        prompt = self.scheduler().due(None, False)
        assert prompt is not None
        self.assertIn("圣诞节", prompt.text)

    def test_busy_returns_none(self):
        self.assertIsNone(self.scheduler().due(None, True))

    def test_night_returns_none(self):
        self.now = datetime(2026, 11, 14, 23, 30)
        self.assertIsNone(self.scheduler().due(None, False))

    def test_state_persists(self):
        scheduler = self.scheduler()
        prompt = scheduler.due(None, False)
        assert prompt is not None
        scheduler.mark(prompt)
        fresh = self.scheduler()
        self.assertIsNone(fresh.due(None, False))

    def test_idle_after_twenty_minutes(self):
        scheduler = self.scheduler()
        prompt = scheduler.due(None, False)
        assert prompt is not None
        scheduler.mark(prompt)

        self.now += timedelta(minutes=46)
        self.now += timedelta(seconds=1)
        idle_since = self.now - timedelta(minutes=30)
        prompt = scheduler.due(idle_since, False)
        self.assertIsNotNone(prompt)
        assert prompt is not None
        self.assertTrue(prompt.key.startswith("idle:"))

    def test_eagerness_and_cooldown_are_configurable(self):
        scheduler = ProactiveScheduler(
            self.path,
            ProactiveSettings(eagerness=5),
            clock=lambda: self.now,
        )
        prompt = scheduler.due(None, False)
        assert prompt is not None
        scheduler.mark(prompt)

        self.now += timedelta(minutes=11)
        prompt = scheduler.due(self.now - timedelta(minutes=6), False)
        self.assertIsNotNone(prompt)
        assert prompt is not None
        self.assertTrue(prompt.key.startswith("idle:"))
        scheduler.mark(prompt)

        # 冷却结束后可以再次搭话，不再按“每小时一次”卡住
        self.now += timedelta(minutes=4)
        prompt = scheduler.due(self.now - timedelta(minutes=10), False)
        self.assertIsNotNone(prompt)

    def test_eagerness_ranges(self):
        self.assertEqual(ProactiveSettings(eagerness=5).idle_range(), (30, 120))
        self.assertEqual(ProactiveSettings(eagerness=5).cooldown_range(), (30, 180))
        self.assertEqual(ProactiveSettings(eagerness=1).idle_range(), (1800, 3600))


if __name__ == "__main__":
    unittest.main()
