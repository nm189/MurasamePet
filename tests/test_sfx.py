import io
import json
import math
import tempfile
import time
import unittest
import wave
from array import array
from pathlib import Path

from murasame.voice.playback import NullPlayer
from murasame.voice.sfx import SfxBank, SfxError, SfxPlayer


def make_wav(seconds: float = 0.2, rate: int = 32000) -> bytes:
    frames = int(rate * seconds)
    samples = array("h", (int(0.3 * 32767 * math.sin(2 * math.pi * 220 * i / rate)) for i in range(frames)))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(samples.tobytes())
    return buffer.getvalue()


class SfxTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "laugh.wav").write_bytes(make_wav())
        self.manifest = self.root / "manifest.json"
        self.manifest.write_text(
            json.dumps({"items": [{"tag": "laugh", "file": "laugh.wav"}]}, ensure_ascii=False),
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_load_and_get(self):
        bank = SfxBank.load(self.manifest)
        self.assertEqual(bank.tags(), ["laugh"])
        self.assertIsNotNone(bank.get("laugh"))
        self.assertIsNone(bank.get("cry"))

    def test_invalid_tag(self):
        self.manifest.write_text(
            json.dumps({"items": [{"tag": "LAUGH!", "file": "laugh.wav"}]}), encoding="utf-8"
        )
        with self.assertRaises(SfxError):
            SfxBank.load(self.manifest)

    def test_missing_file(self):
        self.manifest.write_text(
            json.dumps({"items": [{"tag": "cry", "file": "nope.wav"}]}), encoding="utf-8"
        )
        with self.assertRaises(SfxError):
            SfxBank.load(self.manifest)

    def test_player_play(self):
        bank = SfxBank.load(self.manifest)
        player = NullPlayer()
        sfx = SfxPlayer(bank, player)
        self.assertTrue(sfx.play("laugh"))
        for _ in range(50):
            if player.played:
                break
            time.sleep(0.02)
        self.assertEqual(len(player.played), 1)
        self.assertFalse(sfx.play("unknown"))


if __name__ == "__main__":
    unittest.main()
