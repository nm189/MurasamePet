import tempfile
import unittest
from pathlib import Path
from unittest import mock

from murasame.asr import AsrError, transcribe
from murasame.config import AsrSettings


class AsrTest(unittest.TestCase):
    def test_transcribe_builds_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            python = root / "python.exe"
            python.write_bytes(b"")
            model = root / "model"
            model.mkdir()
            wav = root / "voice.wav"
            wav.write_bytes(b"")
            settings = AsrSettings(python=python, model=model, language="ja")
            with mock.patch("murasame.asr.subprocess.run") as run:
                run.return_value = mock.Mock(returncode=0, stdout="こんにちは\n", stderr="")
                text = transcribe(wav, settings)
            self.assertEqual(text, "こんにちは")
            command = run.call_args[0][0]
            self.assertIn(str(python), command)
            self.assertIn(str(model), command)
            self.assertIn("ja", command)

            with mock.patch("murasame.asr.subprocess.run") as run:
                run.return_value = mock.Mock(returncode=0, stdout="你好\n", stderr="")
                self.assertEqual(transcribe(wav, settings, "zh"), "你好")
            self.assertIn("zh", run.call_args[0][0])

    def test_missing_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            python = root / "python.exe"
            python.write_bytes(b"")
            wav = root / "voice.wav"
            wav.write_bytes(b"")
            settings = AsrSettings(python=python, model=root / "missing")
            with self.assertRaises(AsrError):
                transcribe(wav, settings)


if __name__ == "__main__":
    unittest.main()
