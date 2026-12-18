"""Version 0.7 scene authoring / weather / fire regressions (headless tests)."""
from __future__ import annotations
import json
import math
from pathlib import Path
import tempfile
import unittest
from PIL import Image
from editor.model import LevelDocument
from game.territory.scene_settings import SceneSettings, SCENE_LIMITS, PRESETS, effect_budget
from game.core.state import ArenaSpec
from game.network.protocol import encode,decode,level_data

ROOT=Path(__file__).resolve().parents[1]

class SceneSettingsTest(unittest.TestCase):
    def test_legacy_maps_use_safe_defaults(self):
        for name in ('island01','neon_city','studio_demo'):
            data=json.loads((ROOT/'levels'/f'{name}.json').read_text(encoding='utf-8'))
            spec=ArenaSpec.from_dict(data)
            self.assertFalse(spec.scene_settings.rain_enabled)
            self.assertTrue(spec.scene_settings.fire_enabled)

    def test_all_settings_json_roundtrip(self):
        values=SceneSettings.from_dict(dict(rain_enabled=True,fire_intensity=.9,rain_wind=-2.5,
                                      sun_intensity=1.3,lightning_enabled=True)).to_dict()
        self.assertEqual(SceneSettings.from_dict(json.loads(json.dumps(values))).to_dict(),values)

    def test_rejects_untrusted_config_values(self):
        for key,(lo,hi) in SCENE_LIMITS.items():
            for value in (float('nan'),float('inf'),lo-1,hi+1,'bad',True):
                with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                    SceneSettings.from_dict({key:value})
        for bad in ({'rain_enabled':1},{'fire_enabled':'false'},
                    {'rain_seed':-1},{'rain_seed':1.2},{'unknown':1}):
            with self.assertRaises(ValueError):SceneSettings.from_dict(bad)

    def test_presets_valid_and_finite(self):
        for name,overrides in PRESETS.items():
            with self.subTest(name=name):
                scene=SceneSettings.from_dict(overrides)
                self.assertTrue(all(math.isfinite(getattr(scene,key)) for key in SCENE_LIMITS))

    def test_quality_budgets_bounded(self):
        low=effect_budget('balanced');high=effect_budget('high')
        self.assertLess(low['rain'],high['rain'])
        self.assertLessEqual(high['rain'],320)
        self.assertLessEqual(high['fire']+high['smoke'],270)
        self.assertEqual(low,effect_budget('unrecognized'))

    def test_editor_undo_reload_weather_and_light(self):
        doc=LevelDocument.blank()
        initial=dict(doc.data)
        config=SceneSettings.from_dict(dict(rain_enabled=True,fire_intensity=1.,sun_intensity=.8)).to_dict()
        self.assertTrue(doc.update_properties(scene_settings=config))
        self.assertTrue(doc.undo())
        self.assertEqual(ArenaSpec.from_dict(doc.data).scene_settings,SceneSettings())
        self.assertTrue(doc.redo())
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'scene.json'
            doc.save(path)
            saved=LevelDocument.load(path)
            self.assertEqual(saved.data['scene_settings'],config)

    def test_host_transmits_visual_environment_without_filesystem(self):
        data=LevelDocument.blank().data
        data['scene_settings']=SceneSettings.from_dict(dict(rain_enabled=True,lightning_enabled=True)).to_dict()
        src=ArenaSpec.from_dict(data)
        network=decode(encode({'type':'start','level':level_data(src)}))['level']
        self.assertTrue(ArenaSpec.from_dict(network).scene_settings.lightning_enabled)
        self.assertNotIn('path',network)

    def test_storm_demo_is_valid_and_active(self):
        doc=LevelDocument.load(ROOT/'levels'/'storm_arena.json')
        settings=ArenaSpec.from_dict(doc.data).scene_settings
        self.assertTrue(settings.rain_enabled)
        self.assertTrue(settings.lightning_enabled)
        self.assertGreater(settings.rain_intensity,.5)

    def test_original_flame_smoke_rain_materials_decode(self):
        for name in ('fire_sheet.png','soft_smoke.png','rain_drop.png'):
            path=ROOT/'assets'/'textures'/name
            with self.subTest(name=name),Image.open(path) as img:
                rgba=img.convert('RGBA')
                alpha=rgba.getchannel('A')
                self.assertGreater(alpha.getextrema()[1],80)
                self.assertEqual(alpha.getextrema()[0],0)
                self.assertGreater(rgba.width,16)

    def test_game_and_3d_editor_share_scene_geometry(self):
        src=(ROOT/'editor'/'scene3d.py').read_text(encoding='utf-8')
        self.assertIn('ArenaVisual(self,self.match)',src)
        self.assertIn('self.doc.paint(x,y,self.tool,layer=self.active_layer)',src)
        self.assertIn('self.doc.save(self.path)',src)
        self.assertIn('self.camLens.extrude',src)
        self.assertIn('self.match.world_cell',src)
        self.assertIn('self.doc.undo()',src)

    def test_runtime_cinematic_is_reachable(self):
        arena=(ROOT/'game'/'territory'/'environment.py').read_text(encoding='utf-8')
        game=(ROOT/'game'/'app.py').read_text(encoding='utf-8')
        self.assertIn('self.cinematic=CinematicFX(arena)',arena)
        self.assertIn('self.cinematic.update(dt)',arena)
        self.assertIn('self.world.environment.cinematic.blast(',game)

    def test_builder_requires_live_frozen_3d_editor_smoke(self):
        main=(ROOT/'main.py').read_text(encoding='utf-8')
        builder=(ROOT/'tools'/'windows_builder.py').read_text(encoding='utf-8')
        self.assertIn("'--scene3d-smoke'",builder)
        self.assertIn('smoke_test_scene3d(log)',builder)
        self.assertIn('SCENE3D_SMOKE_PASS',builder)
        self.assertIn('SCENE3D_SMOKE_PASS',main)
        self.assertIn("'--hidden-import', 'editor.scene3d'",builder)

    def test_user_roadmap_includes_visual_priorities(self):
        roadmap=(ROOT/'doc'/'ROADMAP_FA.md').read_text(encoding='utf-8')
        for term in ('0.7.0','سه‌بعدی','آتش','باران','ذرات'):
            self.assertIn(term,roadmap)

if __name__=='__main__':unittest.main()
