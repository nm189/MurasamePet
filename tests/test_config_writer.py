import tempfile
import tomllib
import unittest
from pathlib import Path

from murasame.config_writer import update_text, write

SAMPLE = """# 顶部注释
[llm]
model = "old-model"
temperature = 0.7

[ui]
bubble_ms = 6000
"""


class ConfigWriterTest(unittest.TestCase):
    def test_update_existing_and_add(self):
        out = update_text(
            SAMPLE,
            {
                ("llm", "model"): "deepseek-chat",
                ("ui", "idle_actions"): True,
                ("desktop", "enabled"): False,
            },
        )
        self.assertIn("# 顶部注释", out)
        data = tomllib.loads(out)
        self.assertEqual(data["llm"]["model"], "deepseek-chat")
        self.assertTrue(data["ui"]["idle_actions"])
        self.assertFalse(data["desktop"]["enabled"])

    def test_order_and_sections_preserved(self):
        out = update_text(SAMPLE, {("llm", "temperature"): 0.9})
        self.assertLess(out.index("[llm]"), out.index("[ui]"))
        data = tomllib.loads(out)
        self.assertEqual(data["llm"]["temperature"], 0.9)

    def test_write_without_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            write(path, {("ui", "bubble_ms"): 8000})
            raw = path.read_bytes()
            self.assertNotEqual(raw[:3], b"\xef\xbb\xbf")
            data = tomllib.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["ui"]["bubble_ms"], 8000)


if __name__ == "__main__":
    unittest.main()
