import tempfile
import threading
import time
import unittest
from pathlib import Path

from murasame.app import MurasameApp
from murasame.config import MemorySettings, Settings
from murasame.state import PetState


class FakeRenderer:
    def __init__(self) -> None:
        self.said = []

    def on_state(self, previous: str, current: str) -> None:
        pass

    def say(self, sentence) -> None:
        self.said.append(sentence)

    def close(self) -> None:
        pass


class SlowBackend:
    """第一句立刻给出，之后卡 0.4 秒，方便在中途打断。"""

    def __init__(self) -> None:
        self.started = threading.Event()

    def stream(self, messages):
        yield "[happy] いち|一\n"
        self.started.set()
        time.sleep(0.4)
        yield "[happy] に|二\n"

    def complete(self, messages) -> str:
        return "{}"


class InterruptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.settings = Settings(memory=MemorySettings(data_dir=Path(self.tmp.name)))
        self.renderer = FakeRenderer()
        self.backend = SlowBackend()
        self.app = MurasameApp(self.settings, self.backend, self.renderer)

    def tearDown(self):
        self.tmp.cleanup()

    def test_interrupt_cancels_turn(self):
        thread = threading.Thread(target=self.app.respond, args=("hi",))
        thread.start()
        self.assertTrue(self.backend.started.wait(1.0))
        self.app.interrupt()
        thread.join(3)
        self.assertFalse(thread.is_alive())

        self.assertEqual(self.app.state.state, PetState.IDLE)
        self.assertEqual(len(self.renderer.said), 1)

        messages = []
        for day in self.app.store.days():
            messages += self.app.store.read_day(day)
        # 只留下用户那句，被打断的回复不落盘
        self.assertEqual([message.role for message in messages], ["user"])

    def test_interrupt_when_idle_is_safe(self):
        self.app.interrupt()
        self.assertEqual(self.app.state.state, PetState.IDLE)


if __name__ == "__main__":
    unittest.main()
