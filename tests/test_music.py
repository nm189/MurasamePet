import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from murasame.music import Song, discover, parse_lrc
from murasame.voice.singer import Singer


def write_wav(path: Path, seconds: float = 0.4, rate: int = 32000) -> None:
    import math
    import wave
    from array import array

    frames = int(rate * seconds)
    samples = array("h", (int(0.4 * 32767 * math.sin(2 * math.pi * 220 * i / rate)) for i in range(frames)))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(samples.tobytes())


class MusicTest(unittest.TestCase):
    def test_parse_lrc(self):
        text = "[ar:test]\n[00:01.50]first\n[00:03.00][00:05.25]second\n"
        entries = parse_lrc(text)
        self.assertEqual(entries, [(1.5, "first"), (3.0, "second"), (5.25, "second")])

    def test_discover_and_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "歌手 - 歌名.wav").write_bytes(b"")
            (root / "歌手 - 歌名.lrc").write_text("[00:00.00]词", encoding="utf-8")
            (root / "noext.txt").write_text("x", encoding="utf-8")
            songs = discover(root)
            self.assertEqual(len(songs), 1)
            self.assertEqual(songs[0].title, "歌名")
            self.assertEqual(songs[0].artist, "歌手")
            self.assertIsNotNone(songs[0].lrc)


class SingerTest(unittest.TestCase):
    def test_singer_lines_and_finish(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "song.wav"
            write_wav(wav)
            lrc = Path(tmp) / "song.lrc"
            lrc.write_text("[00:00.00]la\n[00:00.20]la2\n", encoding="utf-8")
            song = Song(path=wav, title="song", lrc=lrc)
            lines = []
            finished = []

            class Player:
                def play(self, data):
                    time.sleep(0.45)

                def stop(self):
                    pass

            singer = Singer(
                Player(),
                on_line=lines.append,
                on_finish=lambda: finished.append(True),
            )
            with mock.patch("murasame.voice.singer.to_wav", return_value=wav):
                self.assertTrue(singer.sing(song))
                deadline = time.time() + 3
                while not finished and time.time() < deadline:
                    time.sleep(0.05)
            self.assertTrue(finished)
            self.assertGreaterEqual(len(lines), 1)
            self.assertEqual(singer.level, 0.0)


if __name__ == "__main__":
    unittest.main()
