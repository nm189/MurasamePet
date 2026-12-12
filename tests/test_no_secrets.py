import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEY_PATTERN = re.compile(r"sk-[A-Za-z0-9]{20,}")
SCAN_DIRS = ("murasame", "tools", "prompts", "tests")


class SecretTest(unittest.TestCase):
    def test_no_hardcoded_api_keys(self):
        hits = []
        for folder in SCAN_DIRS:
            for path in (ROOT / folder).rglob("*"):
                if not path.is_file() or path.suffix not in {".py", ".txt", ".toml", ".md", ".json"}:
                    continue
                try:
                    text = path.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
                if KEY_PATTERN.search(text):
                    hits.append(str(path.relative_to(ROOT)))
        self.assertEqual(hits, [], f"发现硬编码的 API Key：{hits}")


if __name__ == "__main__":
    unittest.main()
