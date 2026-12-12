import json
import tempfile
import unittest
from pathlib import Path

from murasame.config import MemorySettings
from murasame.memory.consolidate import ConsolidationError, consolidate, consolidate_pending
from murasame.memory.store import MemoryStore

DAY = "2026-11-07"


class FakeBackend:
    def __init__(self, payload=None, raw=None):
        self.payload = payload
        self.raw = raw
        self.calls = []

    def stream(self, messages):
        yield ""

    def complete(self, messages):
        self.calls.append(messages)
        if self.raw is not None:
            return self.raw
        return json.dumps(self.payload, ensure_ascii=False)


def make_store(root: str) -> MemoryStore:
    return MemoryStore(MemorySettings(data_dir=Path(root)))


class ConsolidateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = make_store(self.tmp.name)
        self.store.append_message("user", "我下周三要去面试，有点紧张", ts=f"{DAY}T21:00:00+08:00")
        self.store.append_message("assistant", "主人一定可以的。", ts=f"{DAY}T21:00:05+08:00")

    def tearDown(self):
        self.tmp.cleanup()

    def test_success_writes_memory_summary_and_marks_day(self):
        payload = {
            "memories": [
                {
                    "kind": "event",
                    "text": "主人下周三要去面试",
                    "evidence": "我下周三要去面试",
                    "importance": 0.8,
                    "emotion": "neutral",
                }
            ],
            "open_loops": [{"text": "面试结果", "due": "2026-11-15"}],
            "summary": "主人要去面试，有点紧张。",
        }
        result = consolidate(self.store, FakeBackend(payload), DAY)
        self.assertEqual(result.added, 1)
        self.assertEqual(result.loops_added, 1)
        self.assertTrue(self.store.is_consolidated(DAY))
        self.assertEqual(len(self.store.longterm()), 1)
        self.assertEqual(len(self.store.open_loops()), 1)
        summary = Path(result.summary_path).read_text(encoding="utf-8")
        self.assertIn("面试", summary)

    def test_unverifiable_evidence_is_dropped(self):
        payload = {
            "memories": [
                {
                    "kind": "fact",
                    "text": "主人住在东京",
                    "evidence": "我住在东京",
                    "importance": 0.9,
                    "emotion": "neutral",
                }
            ],
            "open_loops": [],
            "summary": "（编造的）",
        }
        result = consolidate(self.store, FakeBackend(payload), DAY)
        self.assertEqual(result.added, 0)
        self.assertEqual(self.store.longterm(), [])
        # 摘要仍然会写，但不会污染长期记忆
        self.assertTrue(self.store.is_consolidated(DAY))

    def test_invalid_json_keeps_day_unconsolidated(self):
        with self.assertRaises(ConsolidationError):
            consolidate(self.store, FakeBackend(raw="我觉得主人很开心"), DAY)
        self.assertFalse(self.store.is_consolidated(DAY))

    def test_cannot_consolidate_twice(self):
        payload = {"memories": [], "open_loops": [], "summary": "平静的一天"}
        consolidate(self.store, FakeBackend(payload), DAY)
        with self.assertRaises(ConsolidationError):
            consolidate(self.store, FakeBackend(payload), DAY)

    def test_missing_day_raises(self):
        with self.assertRaises(ConsolidationError):
            consolidate(self.store, FakeBackend({"memories": [], "open_loops": [], "summary": ""}), "2026-11-06")

    def test_incremental_only_processes_new_messages(self):
        payload = {
            "memories": [],
            "open_loops": [],
            "summary": "第一次整理",
        }
        backend = FakeBackend(payload)
        first = consolidate_pending(self.store, backend, force=True)
        self.assertEqual(first.days, [DAY])
        self.assertEqual(len(backend.calls), 1)

        self.store.append_message("user", "我今天吃了拉面", ts=f"{DAY}T22:00:00+08:00")
        self.store.append_message("assistant", "好吃吗？", ts=f"{DAY}T22:00:05+08:00")
        second = consolidate_pending(self.store, backend, force=True)
        self.assertEqual(second.days, [DAY])
        self.assertEqual(len(backend.calls), 2)
        self.assertIn("拉面", backend.calls[-1][1]["content"])
        self.assertNotIn("面试", backend.calls[-1][1]["content"])

    def test_cursor_prevents_reprocessing(self):
        backend = FakeBackend({"memories": [], "open_loops": [], "summary": ""})
        consolidate_pending(self.store, backend, force=True)
        with self.assertRaises(ConsolidationError):
            consolidate_pending(self.store, backend, force=True)

    def test_short_tail_can_be_forced(self):
        payload = {"memories": [], "open_loops": [], "summary": ""}
        backend = FakeBackend(payload)
        consolidate_pending(self.store, backend, force=True)
        self.store.append_message("user", "晚安", ts=f"{DAY}T23:00:00+08:00")
        with self.assertRaises(ConsolidationError):
            consolidate_pending(self.store, backend, force=False, min_new=8)
        result = consolidate_pending(self.store, backend, force=True)
        self.assertEqual(result.days, [DAY])


if __name__ == "__main__":
    unittest.main()
