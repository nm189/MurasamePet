import unittest

from murasame.protocol import normalize_emotion, parse_line, parse_reply


class ProtocolTest(unittest.TestCase):
    def test_full_line(self):
        sentence = parse_line("[高兴] おはよう、ご主人。|早上好，主人。")
        self.assertIsNotNone(sentence)
        assert sentence is not None
        self.assertEqual(sentence.emotion, "happy")
        self.assertEqual(sentence.ja, "おはよう、ご主人。")
        self.assertEqual(sentence.zh, "早上好，主人。")

    def test_fullwidth_tag_and_pipe(self):
        sentence = parse_line("【害羞】べ、別に……｜才、才没有……")
        assert sentence is not None
        self.assertEqual(sentence.emotion, "bashful")
        self.assertEqual(sentence.zh, "才、才没有……")

    def test_missing_tag_is_neutral(self):
        sentence = parse_line("おはよう。|早上好。")
        assert sentence is not None
        self.assertEqual(sentence.emotion, "neutral")

    def test_missing_translation_is_empty(self):
        sentence = parse_line("[平静] そうか。")
        assert sentence is not None
        self.assertEqual(sentence.zh, "")

    def test_stage_direction_removed(self):
        sentence = parse_line("[happy] （微笑）おはよう。|（微笑）早上好。")
        assert sentence is not None
        self.assertEqual(sentence.ja, "おはよう。")
        self.assertEqual(sentence.zh, "早上好。")

    def test_unknown_emotion_falls_back(self):
        self.assertEqual(normalize_emotion("狂喜"), "neutral")
        sentence = parse_line("[狂喜] やった！|太好了！")
        assert sentence is not None
        self.assertEqual(sentence.emotion, "neutral")

    def test_parse_reply_skips_empty_lines(self):
        sentences = parse_reply("\n[happy] あ\n\n[bashful] い|衣\n")
        self.assertEqual([s.ja for s in sentences], ["あ", "い"])

    def test_sound_tag(self):
        sentence = parse_line("[happy] えへへ|嘿嘿|laugh")
        assert sentence is not None
        self.assertEqual(sentence.sound, "laugh")

    def test_invalid_sound_tag_ignored(self):
        sentence = parse_line("[happy] あ|啊|!!!")
        assert sentence is not None
        self.assertEqual(sentence.sound, "")

    def test_new_aliases(self):
        self.assertEqual(normalize_emotion("无奈"), "yielding")
        self.assertEqual(normalize_emotion("撒娇"), "kittenish")
        self.assertEqual(normalize_emotion("温柔"), "bashful")

    def test_blank_line_none(self):
        self.assertIsNone(parse_line("   "))


if __name__ == "__main__":
    unittest.main()
