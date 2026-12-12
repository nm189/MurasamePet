import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from murasame.config import MemorySettings
from murasame.memory.models import MemoryRecord, OpenLoop
from murasame.memory.store import MemoryStore


def make_store(root: str, **kwargs) -> MemoryStore:
    return MemoryStore(MemorySettings(data_dir=Path(root), **kwargs))


class MemoryStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = make_store(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_append_and_read_day(self):
        self.store.append_message("user", "你好", ts="2026-11-08T10:00:00+08:00")
        self.store.append_message("assistant", "呀吼", ts="2026-11-08T10:00:05+08:00")
        messages = self.store.read_day("2026-11-08")
        self.assertEqual([m.text for m in messages], ["你好", "呀吼"])
        self.assertEqual([m.role for m in messages], ["user", "assistant"])

    def test_recent_messages_order(self):
        self.store.append_message("user", "昨天", ts="2026-11-07T10:00:00+08:00")
        self.store.append_message("user", "今天", ts="2026-11-08T10:00:00+08:00")
        self.assertEqual([m.text for m in self.store.recent_messages(10)], ["昨天", "今天"])

    def test_upsert_dedupes_by_fingerprint(self):
        record = MemoryRecord(
            id="rec1", kind="fact", text="主人喜欢拉面", evidence="我喜欢拉面",
            importance=0.7, emotion="happy", date="2026-11-08",
        )
        self.assertEqual(self.store.upsert_records([record]), (1, 0))
        self.assertEqual(self.store.upsert_records([record]), (0, 1))
        self.assertEqual(len(self.store.longterm()), 1)

    def test_forget_by_substring(self):
        record = MemoryRecord(
            id="rec1", kind="fact", text="主人喜欢拉面", evidence="我喜欢拉面",
            importance=0.7, emotion="happy", date="2026-11-08",
        )
        self.store.upsert_records([record])
        self.assertEqual(self.store.forget("拉面"), 1)
        self.assertEqual(self.store.longterm(), [])

    def test_open_loops_dedupe_and_due(self):
        loop = OpenLoop(id="l1", text="下周三去面试", due="2026-11-10")
        self.assertEqual(self.store.upsert_loops([loop]), 1)
        self.assertEqual(self.store.upsert_loops([loop]), 0)
        self.assertEqual(len(self.store.due_loops(date(2026, 11, 11))), 1)
        self.assertEqual(len(self.store.due_loops(date(2026, 11, 9))), 0)

    def test_rotate_compresses_then_removes(self):
        self.store.append_message("user", "很久以前", ts="2026-10-01T10:00:00+08:00")
        compressed, removed = self.store.rotate(date(2026, 10, 10))
        self.assertEqual((compressed, removed), (1, 0))
        self.assertFalse((Path(self.tmp.name) / "raw" / "2026-10-01.jsonl").exists())
        self.assertTrue((Path(self.tmp.name) / "raw" / "2026-10-01.jsonl.gz").exists())

    def test_rotate_removes_archived(self):
        raw = Path(self.tmp.name) / "raw" / "2026-01-01.jsonl"
        raw.write_text('{"id":"x","ts":"2026-01-01T00:00:00","role":"user","text":"旧"}\n', encoding="utf-8")
        compressed, removed = self.store.rotate(date(2026, 6, 1))
        self.assertEqual((compressed, removed), (0, 1))
        self.assertFalse(raw.exists())

    @unittest.skipUnless(sys.platform == "win32", "DPAPI 仅 Windows")
    def test_encrypt_roundtrip(self):
        store = make_store(self.tmp.name, encrypt=True)
        store.append_message("user", "加密的悄悄话", ts="2026-11-08T10:00:00+08:00")
        raw = Path(self.tmp.name) / "raw" / "2026-11-08.jsonl"
        self.assertTrue(raw.read_bytes().startswith(b"MRM1"))
        self.assertEqual(store.read_day("2026-11-08")[0].text, "加密的悄悄话")


if __name__ == "__main__":
    unittest.main()
