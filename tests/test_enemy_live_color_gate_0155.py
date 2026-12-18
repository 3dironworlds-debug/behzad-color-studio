"""The black-character screenshot from 0.15.4 must fail the 0.15.5 GPU gate."""
from pathlib import Path
import tempfile
import unittest
from PIL import Image,ImageDraw
from tools.character_color_smoke import check_enemy_colour,DarkCharacterError

class RealGpuColourGateTests(unittest.TestCase):
    def test_gray_dark_enemy_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'black.png'
            im=Image.new('RGB',(1100,700),(119,137,158))
            ImageDraw.Draw(im).rectangle((240,240,355,580),fill=(22,22,24))
            im.save(p)
            with self.assertRaisesRegex(DarkCharacterError,'remains black'):
                check_enemy_colour(p)

    def test_orange_enemy_is_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'coloured.png'
            im=Image.new('RGB',(1100,700),(119,137,158))
            ImageDraw.Draw(im).rectangle((260,310,330,480),fill=(220,100,52))
            im.save(p)
            result=check_enemy_colour(p)
            self.assertGreater(result['orange_pixels'],100)

    def test_builder_enforces_live_gpu_screenshot_before_publish(self):
        root=Path(__file__).resolve().parents[1]
        src=(root/'tools/windows_builder.py').read_text(encoding='utf-8')
        self.assertIn('character_turntable.py',src)
        self.assertIn('--smoke-output',src)
        self.assertIn('character_material_smoke.png',src)
        self.assertIn('smoke_test_staged_exe(log)',src)

if __name__=='__main__':unittest.main()
