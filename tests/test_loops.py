import tempfile
import unittest
from pathlib import Path

from murasame.app import MurasameApp
from murasame.config import MemorySettings, Settings
from murasame.memory.models import OpenLoop
from murasame.memory.store import MemoryStore
from murasame.state import PetState


class FakeRenderer:
    def on_state(self, previous: str, current: str) -> None:
        pass

    def say(self, sentence) -> None:
        pass

    def close(self) -> None:
        pass


class FakeBackend:
    def stream(self, messages):
        yield "[neutral] あ|啊\n"

    def complete(self, messages) -> str:
        return "{}"


class LoopClosureTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.settings = Settings(memory=MemorySettings(data_dir=Path(self.tmp.name)))
        self.store = MemoryStore(self.settings.memory)
        self.loop = OpenLoop(id="l1", text="面试结果", due="2020-01-01")
        self.store.upsert_loops([self.loop])

    def tearDown(self):
        self.tmp.cleanup()

    def test_due_then_asked(self):
        self.assertEqual(len(self.store.due_loops()), 1)
        self.assertEqual(self.store.mark_loops_asked(["l1"]), 1)
        self.assertEqual(self.store.due_loops(), [])
        self.assertEqual(self.store.open_loops()[0].status, "asked")

    def test_set_done(self):
        self.assertTrue(self.store.set_loop_status("l1", "done"))
        self.assertEqual(self.store.open_loops()[0].status, "done")
        self.assertEqual(self.store.due_loops(), [])

    def test_unknown_loop(self):
        self.assertFalse(self.store.set_loop_status("nope", "done"))
        self.assertEqual(self.store.mark_loops_asked(["nope"]), 0)

    def test_remove_loop(self):
        self.assertTrue(self.store.remove_loop("l1"))
        self.assertEqual(self.store.open_loops(), [])
        self.assertFalse(self.store.remove_loop("l1"))

    def test_summary_days(self):
        self.store.write_summary("2026-01-02", "# b")
        self.store.write_summary("2026-01-01", "# a")
        self.assertEqual(self.store.summary_days(), ["2026-01-01", "2026-01-02"])

    def test_app_marks_loop_asked_after_reply(self):
        app = MurasameApp(self.settings, FakeBackend(), FakeRenderer(), store=self.store)
        app.respond("你好")
        self.assertEqual(self.store.open_loops()[0].status, "asked")

    def test_proactive_hint_does_not_close_loop(self):
        app = MurasameApp(self.settings, FakeBackend(), FakeRenderer(), store=self.store)
        app.speak_hint("现在是傍晚，说句问候")
        self.assertEqual(self.store.open_loops()[0].status, "open")


if __name__ == "__main__":
    unittest.main()
