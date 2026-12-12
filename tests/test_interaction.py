import tempfile
import unittest
from pathlib import Path

from murasame.gui.state import load_position, save_position
from murasame.gui.tap import TAP_HINT, TAP_MOTION, TAP_ZONES, tap_area


class TapTest(unittest.TestCase):
    def test_zones_are_ordered(self):
        self.assertEqual([name for name, _, _ in TAP_ZONES], ["hair", "face", "chest", "skirt", "leg"])
        self.assertAlmostEqual(TAP_ZONES[0][1], 0.0)

    def test_boundaries(self):
        self.assertEqual(tap_area(0.0), "hair")
        self.assertEqual(tap_area(0.16), "hair")
        self.assertEqual(tap_area(0.17), "face")
        self.assertEqual(tap_area(0.30), "face")
        self.assertEqual(tap_area(0.31), "chest")
        self.assertEqual(tap_area(0.46), "chest")
        self.assertEqual(tap_area(0.47), "skirt")
        self.assertEqual(tap_area(0.62), "skirt")
        self.assertEqual(tap_area(0.63), "leg")
        self.assertEqual(tap_area(1.0), "leg")

    def test_out_of_range_clamped(self):
        self.assertEqual(tap_area(-0.5), "hair")
        self.assertEqual(tap_area(2.0), "leg")

    def test_every_area_has_motion_and_hint(self):
        for name, _, _ in TAP_ZONES:
            self.assertIn(name, TAP_MOTION)
            self.assertIn(name, TAP_HINT)


class UiStateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_roundtrip(self):
        self.assertIsNone(load_position(self.root))
        save_position(self.root, 100, 200)
        self.assertEqual(load_position(self.root), (100, 200))

    def test_broken_file(self):
        (self.root / "ui_state.json").write_text("not json", encoding="utf-8")
        self.assertIsNone(load_position(self.root))


if __name__ == "__main__":
    unittest.main()
