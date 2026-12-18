"""Regressions reported by Windows user: shader-white water and cp1252 tests."""
from __future__ import annotations
import math
from pathlib import Path
import re
import unittest
from PIL import Image
from game.territory.water_settings import WaterSettings,gerstner_height,gerstner_height_gradient
from game.core.visual_check import white_ocean_detected

ROOT=Path(__file__).resolve().parents[1]

class WhiteWaterRegressions(unittest.TestCase):
    def test_glsl_330_has_no_reserved_smooth_variable(self):
        frag=(ROOT/'assets/shaders/ocean.frag').read_text(encoding='utf-8')
        self.assertNotRegex(frag,r'\bfloat\s+smooth\s*[=;]')
        self.assertNotRegex(frag,r'\bfloat\s+reflect\s*[=;]')
        self.assertIn('glossFactor',frag)
        self.assertIn('reflectionWeight',frag)

    def test_shader_uses_colored_water_vertex_fallback(self):
        source=(ROOT/'game/territory/water.py').read_text(encoding='utf-8')
        self.assertIn('color.addData4f(*_fallback_color(',source)
        self.assertNotIn('else (1.,1.,1.,1.)',source)
        self.assertIn('self.root.clearShader()',source)
        self.assertIn('def _shader_health_probe(',source)
        self.assertIn("ui_texture('textures','ocean_detail.png')",source)
        from PIL import Image
        with Image.open(ROOT/'assets/textures/ocean_detail.png') as im:
            im.load()
            self.assertEqual(im.size,(512,512))

    def test_detector_identifies_white_screenshot_not_blue_water(self):
        white=Image.new('RGB',(1649,900),'white')
        ocean=Image.new('RGB',(1649,900),(28,96,148))
        self.assertTrue(white_ocean_detected(white))
        self.assertFalse(white_ocean_detected(ocean))
        for rel_x,rel_y in ((.10,.52),(.90,.52)):
            ocean.putpixel((int(ocean.width*rel_x),int(ocean.height*rel_y)),(255,255,255))
        self.assertTrue(white_ocean_detected(ocean))

    def test_great_waves_and_exact_slope(self):
        cfg=WaterSettings(amplitude=.75, wavelength=7.2, direction=54.)
        for x,y,t in ((0.,0.,0.),(7.8,-10.2,4.1),(1.2,4.4,.7)):
            height,gx,gy=gerstner_height_gradient(x,y,t,cfg)
            self.assertAlmostEqual(height,gerstner_height(x,y,t,cfg),places=11)
            dt=.0001
            self.assertAlmostEqual(gx,(gerstner_height(x+dt,y,t,cfg)-gerstner_height(x-dt,y,t,cfg))/(2*dt),places=6)
            self.assertAlmostEqual(gy,(gerstner_height(x,y+dt,t,cfg)-gerstner_height(x,y-dt,t,cfg))/(2*dt),places=6)

    def test_lit_cpu_ocean_stays_deep_blue_and_animated(self):
        from game.territory.water import _fallback_color
        config=WaterSettings(palette='ocean')
        values=[]
        for x,y,t in ((1,2,0),(-5,6,2.3),(8,-2,4.6)):
            h,gx,gy=gerstner_height_gradient(x,y,t,config)
            r,g,b,a=_fallback_color(h,x,y,t,config,gx,gy)
            self.assertLess(r,.93)
            self.assertGreater(b,r)
            self.assertLessEqual(max(r,g,b),.93)
            self.assertEqual(a,1.0)
            values.append((r,g,b))
        self.assertGreater(sum(abs(a-b) for a,b in zip(values[0],values[1])),.025)

    def test_windows_utf8_test_source_reads(self):
        for test in (ROOT/'tests').glob('test_*.py'):
            source=test.read_text(encoding='utf-8')
            if test.name != Path(__file__).name:
                self.assertNotIn('.read_text()',source,test.name)

if __name__=='__main__':unittest.main()
