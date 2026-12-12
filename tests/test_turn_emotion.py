import unittest

from murasame.app import MurasameApp
from murasame.protocol import Sentence


class Recorder:
    def __init__(self):
        self.events = []

    def on_emotion(self, emotion, sound=""):
        self.events.append((emotion, sound))


class TurnEmotionTest(unittest.TestCase):
    def test_one_emotion_per_turn(self):
        app = object.__new__(MurasameApp)
        app.renderer = Recorder()
        app._turn_emotion = None

        app._emotion(Sentence("happy", "うれしい", "开心"))
        app._emotion(Sentence("sad", "かなしい", "难过"))
        app._emotion(Sentence("angry", "おこ", "生气", "laugh"))

        self.assertEqual([event[0] for event in app.renderer.events], ["happy", "happy", "happy"])
        self.assertEqual(app.renderer.events[-1][1], "laugh")


if __name__ == "__main__":
    unittest.main()
