"""0.17.10: cinematic icon/effect upgrade for four powers."""
from __future__ import annotations
import unittest
from pathlib import Path
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]

class Stage01710UpgradeTests(unittest.TestCase):
    def test_preview_and_icons_exist(self):
        preview=ROOT/'doc'/'POWER_ICONS_01710_PREVIEW.png'
        self.assertTrue(preview.is_file())
        with Image.open(preview) as im:
            self.assertGreaterEqual(im.size[0],600)
            self.assertGreaterEqual(im.size[1],200)
        for name in ('meteor_shower','paint_drones','hologram_decoys','giant_robot'):
            path=ROOT/'assets'/'ui'/'powers'/f'{name}.png'
            self.assertTrue(path.is_file())
            with Image.open(path) as im:
                self.assertEqual(im.size,(128,128))
                self.assertEqual(im.mode,'RGBA')
                self.assertIsNotNone(im.getbbox())

    def test_cinematic_emitters_are_registered_in_special_visuals(self):
        src=(ROOT/'game'/'effects'/'special_visual.py').read_text('utf8')
        for token in ('_emit_meteor_trail','_emit_drone_spray','_emit_hologram_glimmer','_emit_robot_stomp'):
            self.assertIn(token,src)
        self.assertIn("elif kind=='meteor_shower':",src)
        self.assertIn("elif kind=='paint_drones':",src)
        self.assertIn("elif kind=='hologram_decoys':",src)
        self.assertIn("elif kind=='giant_robot':",src)

    def test_special_impact_has_four_power_specific_branches(self):
        src=(ROOT/'game'/'effects'/'paint.py').read_text('utf8')
        for token in ("if kind=='meteor_shower'", "elif kind=='paint_drones'", "elif kind=='hologram_decoys'", "elif kind=='giant_robot'"):
            self.assertIn(token,src)

if __name__=='__main__':
    unittest.main()
