import io
import json
import math
import tempfile
import threading
import unittest
import wave
from array import array
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from murasame.protocol import Sentence
from murasame.voice.gpt_sovits import GPTSoVITSClient, TTSError
from murasame.voice.manifest import ManifestError, RefTable
from murasame.voice.playback import NullPlayer, envelope, wav_info
from murasame.voice.speaker import Speaker


def make_wav(seconds: float = 1.0, rate: int = 32000, channels: int = 1, amp: float = 0.5) -> bytes:
    frames = int(rate * seconds)
    samples = array("h", (int(amp * 32767 * math.sin(2 * math.pi * 220 * i / rate)) for i in range(frames)))
    if channels > 1:
        samples = array("h", [value for value in samples for _ in range(channels)])
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(samples.tobytes())
    return buffer.getvalue()


class VoiceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "neutral_01.wav").write_bytes(make_wav())
        (self.root / "happy_01.wav").write_bytes(make_wav())
        (self.root / "happy_02.wav").write_bytes(make_wav())
        self.manifest = self.root / "manifest.json"
        self.manifest.write_text(
            json.dumps(
                {
                    "voice": "test",
                    "items": [
                        {"file": "neutral_01.wav", "emotion": "neutral", "text": "そうか。"},
                        {"file": "happy_01.wav", "emotion": "happy", "text": "やった！"},
                        {"file": "happy_02.wav", "emotion": "happy", "text": "いいぞ！"},
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_manifest_pick_rotates(self):
        refs = RefTable.load(self.manifest)
        first = refs.pick("happy")
        second = refs.pick("happy")
        self.assertNotEqual(first.path, second.path)
        self.assertEqual(refs.pick("sad").emotion, "neutral")  # 回落到 neutral

    def test_manifest_rejects_unknown_emotion(self):
        payload = json.loads(self.manifest.read_text(encoding="utf-8"))
        payload["items"][0]["emotion"] = "狂喜"
        self.manifest.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(ManifestError):
            RefTable.load(self.manifest)

    def test_wav_info_and_envelope(self):
        data = make_wav(seconds=1.0, amp=0.5)
        rate, channels, duration = wav_info(data)
        self.assertEqual((rate, channels), (32000, 1))
        self.assertAlmostEqual(duration, 1.0, places=2)
        levels = envelope(data)
        self.assertGreater(len(levels), 10)
        self.assertTrue(all(0.0 <= level <= 1.0 for level in levels))
        self.assertGreater(sum(levels) / len(levels), 0.3)

    def test_speaker_plays_in_order(self):
        refs = RefTable.load(self.manifest)
        client = GPTSoVITSClient("http://127.0.0.1:1", refs)
        client.synthesize = lambda sentence: make_wav(seconds=0.1)  # 跳过网络

        player = NullPlayer()
        speaker = Speaker(client, player)
        speaker.enqueue(Sentence("happy", "ひとつ", "一"))
        speaker.enqueue(Sentence("neutral", "ふたつ", "二"))
        speaker.wait()
        self.assertEqual(len(player.played), 2)
        self.assertEqual(speaker.level, 0.0)

    def test_speaker_survives_tts_error(self):
        refs = RefTable.load(self.manifest)
        client = GPTSoVITSClient("http://127.0.0.1:1", refs)

        def boom(sentence):
            raise TTSError("炸了")

        client.synthesize = boom
        errors = []
        player = NullPlayer()
        speaker = Speaker(client, player, on_error=lambda sentence, exc: errors.append(exc))
        speaker.enqueue(Sentence("happy", "ひとつ", "一"))
        speaker.wait()
        self.assertEqual(player.played, [])
        self.assertEqual(len(errors), 1)


class BlockingPlayer:
    """第一次播放会卡住，用来验证"边播边合成下一句"。"""

    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()
        self.played: list[bytes] = []

    def play(self, wav: bytes) -> None:
        self.started.set()
        self.release.wait(5)
        self.played.append(wav)

    def stop(self) -> None:
        self.release.set()


class PrefetchClient:
    def __init__(self) -> None:
        self.calls = 0
        self.second_started = threading.Event()

    def synthesize(self, sentence):
        self.calls += 1
        if self.calls == 2:
            self.second_started.set()
        return make_wav(seconds=0.1)


class PrefetchTest(unittest.TestCase):
    def test_next_sentence_synthesized_while_playing(self):
        client = PrefetchClient()
        player = BlockingPlayer()
        speaker = Speaker(client, player)
        speaker.enqueue(Sentence("happy", "いち", "一"))
        speaker.enqueue(Sentence("happy", "に", "二"))

        self.assertTrue(player.started.wait(2))
        # 第一句还在播，第二句已经开始合成
        self.assertTrue(client.second_started.wait(2))
        player.release.set()
        speaker.wait()
        self.assertEqual(len(player.played), 2)
        self.assertEqual(speaker.level, 0.0)


class StartCallbackTest(unittest.TestCase):
    def test_start_callback_fires_before_playback(self):
        events = []

        class RecordingPlayer:
            def play(self, wav):
                events.append(("play",))

            def stop(self):
                pass

        speaker = Speaker(
            PrefetchClient(),
            RecordingPlayer(),
            on_start=lambda sentence, duration: events.append(("start", duration)),
        )
        speaker.enqueue(Sentence("happy", "いち", "一"))
        speaker.wait()
        self.assertTrue(events)
        self.assertEqual(events[0][0], "start")
        self.assertGreater(events[0][1], 0)


class FakeTTSServer:
    def __init__(self):
        self.payloads = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                outer.payloads.append(payload)
                body = make_wav(seconds=0.2)
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()

    @property
    def base_url(self):
        host, port = self.server.server_address
        return f"http://{host}:{port}"


class ClientTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "happy_01.wav").write_bytes(make_wav())
        (self.root / "happy_02.wav").write_bytes(make_wav())
        self.manifest = self.root / "manifest.json"
        self.manifest.write_text(
            json.dumps(
                {
                    "voice": "test",
                    "items": [
                        {"file": "happy_01.wav", "emotion": "happy", "text": "やった！"},
                        {"file": "happy_02.wav", "emotion": "happy", "text": "いいぞ！"},
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_request_payload(self):
        with FakeTTSServer() as fake:
            client = GPTSoVITSClient(fake.base_url, RefTable.load(self.manifest))
            data = client.synthesize(Sentence("happy", "おはよう", "早上好"))
            self.assertTrue(data.startswith(b"RIFF"))
            payload = fake.payloads[0]
            self.assertEqual(payload["text"], "おはよう")
            self.assertEqual(payload["text_lang"], "ja")
            self.assertEqual(payload["media_type"], "wav")
            self.assertEqual(payload["sample_steps"], 16)
            self.assertIn("happy_01.wav", payload["ref_audio_path"])
            self.assertEqual(payload["prompt_text"], "やった！")

    def test_stable_ref_by_default_and_rotation_opt_in(self):
        with FakeTTSServer() as fake:
            client = GPTSoVITSClient(fake.base_url, RefTable.load(self.manifest))
            client.synthesize(Sentence("happy", "あ", "啊"))
            client.synthesize(Sentence("happy", "い", "一"))
            names = [Path(payload["ref_audio_path"]).name for payload in fake.payloads]
            self.assertEqual(names, ["happy_01.wav", "happy_01.wav"])

            client.rotate_refs = True
            client.synthesize(Sentence("happy", "う", "呜"))
            client.synthesize(Sentence("happy", "え", "诶"))
            names = [Path(payload["ref_audio_path"]).name for payload in fake.payloads[-2:]]
            self.assertEqual(names, ["happy_01.wav", "happy_02.wav"])

    def test_http_error(self):
        with self.assertRaises(TTSError):
            GPTSoVITSClient("http://127.0.0.1:1", RefTable.load(self.manifest)).synthesize(
                Sentence("happy", "あ", "啊")
            )


if __name__ == "__main__":
    unittest.main()
