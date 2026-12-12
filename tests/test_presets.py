import unittest

from murasame.protocol import EMOTIONS
from murasame.gui.presets import (
    ALL_EXPRESSIONS,
    EMOTION_EXPRESSIONS,
    pick_expression,
)


class PresetsTest(unittest.TestCase):
    def test_every_emotion_has_mapping(self):
        for emotion in EMOTIONS:
            self.assertTrue(EMOTION_EXPRESSIONS.get(emotion))

    def test_mapped_expressions_exist(self):
        for names in EMOTION_EXPRESSIONS.values():
            for name in names:
                if name is not None:
                    self.assertIn(name, ALL_EXPRESSIONS)

    def test_neutral_is_empty(self):
        self.assertEqual(EMOTION_EXPRESSIONS["neutral"], [None])

    def test_sound_prefers_variant(self):
        self.assertEqual(pick_expression("happy", "laugh"), "laugh")
        self.assertEqual(pick_expression("sad", "cry"), "sad_cry")
        self.assertIn(pick_expression("happy"), EMOTION_EXPRESSIONS["happy"])


if __name__ == "__main__":
    unittest.main()
