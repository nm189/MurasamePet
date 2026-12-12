import unittest
from datetime import date

from murasame.memory.models import MemoryRecord, OpenLoop
from murasame.memory.recall import due_open_loops, format_memory_block, recall


def record(id: str, text: str, kind: str = "fact", importance: float = 0.6, day: str = "2026-11-01") -> MemoryRecord:
    return MemoryRecord(
        id=id, kind=kind, text=text, evidence=text,
        importance=importance, emotion="neutral", date=day,
    )


class RecallTest(unittest.TestCase):
    def setUp(self):
        self.records = [
            record("a", "主人下周三去面试", kind="event", importance=0.8),
            record("b", "主人喜欢吃拉面", kind="preference", importance=0.6),
            record("c", "主人的猫叫团子", kind="fact", importance=0.7),
        ]

    def test_query_matches_relevant_memory(self):
        self.assertEqual(recall("面试", self.records)[0].id, "a")
        self.assertEqual(recall("拉面", self.records)[0].id, "b")

    def test_no_match_returns_empty(self):
        self.assertEqual(recall("量子力学", self.records), [])

    def test_blank_query_returns_empty(self):
        self.assertEqual(recall("   ", self.records), [])

    def test_only_active_records(self):
        inactive = record("d", "主人要戒烟", kind="event")
        inactive.status = "superseded"
        self.assertEqual([r.id for r in recall("戒烟", [inactive])], [])

    def test_due_open_loops(self):
        loops = [
            OpenLoop(id="1", text="去面试", due="2026-11-10"),
            OpenLoop(id="2", text="取快递", due="2026-12-01"),
            OpenLoop(id="3", text="没有日期", due=None),
        ]
        due = due_open_loops(loops, today=date(2026, 11, 11))
        self.assertEqual([loop.id for loop in due], ["1"])

    def test_format_memory_block(self):
        block = format_memory_block([record("a", "主人去面试")], [])
        self.assertIn("【记忆】", block)
        self.assertIn("主人去面试", block)
        self.assertEqual(format_memory_block([], []), "")


if __name__ == "__main__":
    unittest.main()
