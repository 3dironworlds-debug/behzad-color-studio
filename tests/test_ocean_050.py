import json,math,unittest
from pathlib import Path
from dataclasses import replace
from game.territory.water_settings import WaterSettings,CONTROLS,PALETTES,gerstner_height
from game.core.state import ArenaSpec
from editor.model import LevelDocument

ROOT=Path(__file__).resolve().parents[1]

class OceanTests(unittest.TestCase):
    def test_water_profiles_are_valid(self):
        for p in (ROOT/'levels').glob('*.json'):
            data=json.loads(p.read_text(encoding='utf8'))
            self.assertEqual(len(data['water_settings']),20)
            obj=ArenaSpec.from_dict(data)
            self.assertIsInstance(obj.water_settings,WaterSettings)

    def test_old_maps_still_work(self):
        spec=ArenaSpec.from_dict({'width':14,'height':10})
        self.assertEqual(spec.water_settings.palette,'ocean')

    def test_limits_and_unknown_controls(self):
        for name,(label,low,high,default) in CONTROLS.items():
            with self.subTest(name=name):
                with self.assertRaises(ValueError):WaterSettings.from_dict({name:high+10})
                with self.assertRaises(ValueError):WaterSettings.from_dict({name:float('nan')})
        with self.assertRaises(ValueError):WaterSettings.from_dict({'bad':10})
        with self.assertRaises(ValueError):WaterSettings.from_dict({'shader':'True'})
        with self.assertRaises(ValueError):WaterSettings.from_dict({'palette':'missing'})

    def test_ocean_waves_are_bounded_and_dynamic(self):
        p=WaterSettings(amplitude=.8, wave_speed=2.1)
        heights=[gerstner_height(i*2.,j*3.,t,p)
                 for i in range(10) for j in range(5) for t in (0,1,2)]
        self.assertTrue(all(math.isfinite(a) and abs(a)<=.8001 for a in heights))
        self.assertGreater(max(heights)-min(heights),.8)

    def test_water_parameters_roundtrip_undo(self):
        doc=LevelDocument.blank()
        v=WaterSettings.from_dict({'palette':'arctic','foam':1.8,'shader':False}).to_dict()
        self.assertTrue(doc.update_properties(water_settings=v))
        self.assertEqual(doc.data['water_settings']['foam'],1.8)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.data['water_settings']['foam'],.72)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.data['water_settings']['palette'],'arctic')

    def test_shader_assets_are_bundled(self):
        for path in ('assets/shaders/ocean.vert','assets/shaders/ocean.frag','assets/textures/ocean_normal.png'):
            self.assertTrue((ROOT/path).is_file(),path)
            self.assertGreater((ROOT/path).stat().st_size,100)
        self.assertIn('fresnel',(ROOT/'assets/shaders/ocean.frag').read_text(encoding='utf-8'))
        self.assertIn('gl_Position',(ROOT/'assets/shaders/ocean.vert').read_text(encoding='utf-8'))
