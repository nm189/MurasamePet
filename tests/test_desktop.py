import tempfile
import unittest
from pathlib import Path
from unittest import mock

from murasame import desktop
from murasame.app import MurasameApp
from murasame.config import DesktopSettings, MemorySettings, Settings


class DesktopFormatTest(unittest.TestCase):
    def test_format_both(self):
        window = desktop.ForegroundWindow("GitHub - Chrome", "chrome.exe")
        self.assertEqual(
            desktop.format_context(window),
            "【主人现在】前台程序：Chrome；窗口标题：GitHub - Chrome",
        )

    def test_process_only(self):
        window = desktop.ForegroundWindow("", "Code.exe")
        self.assertEqual(desktop.format_context(window), "【主人现在】前台程序：VS Code")

    def test_none(self):
        self.assertEqual(desktop.format_context(None), "")

    def test_title_truncated(self):
        window = desktop.ForegroundWindow("x" * 200, "chrome.exe")
        block = desktop.format_context(window, max_title=20)
        self.assertIn("x" * 20, block)
        self.assertNotIn("x" * 21, block)

    def test_unknown_process_kept(self):
        self.assertEqual(desktop.friendly_name("someapp.exe"), "someapp.exe")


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


class DesktopInjectionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.settings = Settings(memory=MemorySettings(data_dir=Path(self.tmp.name)))
        self.app = MurasameApp(self.settings, FakeBackend(), FakeRenderer())

    def tearDown(self):
        self.tmp.cleanup()

    def test_context_injected(self):
        with mock.patch("murasame.app.desktop.context_block", return_value="【主人现在】前台程序：Chrome"):
            content = self.app._system_messages("你好")[0]["content"]
        self.assertIn("前台程序：Chrome", content)

    def test_disabled(self):
        settings = Settings(
            memory=MemorySettings(data_dir=Path(self.tmp.name)),
            desktop=DesktopSettings(enabled=False),
        )
        app = MurasameApp(settings, FakeBackend(), FakeRenderer())
        with mock.patch("murasame.app.desktop.context_block") as patched:
            content = app._system_messages("你好")[0]["content"]
        patched.assert_not_called()
        self.assertNotIn("前台程序", content)


if __name__ == "__main__":
    unittest.main()
