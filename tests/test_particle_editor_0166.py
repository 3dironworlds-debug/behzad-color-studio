"""0.16.8: particle editor domain, LAN safety, runtime links and live GUI tests."""
from __future__ import annotations
import json
import math
import os
from pathlib import Path
import tempfile
import time
import unittest

from editor.model import LevelDocument
from game.core.state import ArenaSpec, Match
from game.effects.particle_settings import (ParticleLibrary, ParticleStyle, SLOTS,
                                            RANGES, LABELS, color_rgb)
from game.network.protocol import level_data, encode, MAX_FRAME

ROOT=Path(__file__).resolve().parents[1]


class ParticleEditorTests(unittest.TestCase):
    def setUp(self):self.doc=LevelDocument.blank()

    def test_blank_map_uses_empty_library_and_safe_defaults(self):
        self.assertEqual(self.doc.data['particle_profiles'],{'version':1,'slots':{}})
        spec=ArenaSpec.from_dict(self.doc.data)
        self.assertEqual(spec.particle_profiles,ParticleLibrary())
        self.assertEqual(spec.particle_profiles.get('rain'),ParticleStyle())

    def test_older_maps_remain_compatible_without_overrides(self):
        for name in ('island01','neon_city','storm_arena','material_showcase'):
            data=json.loads((ROOT/'levels'/f'{name}.json').read_text(encoding='utf-8'))
            self.assertEqual(ArenaSpec.from_dict(data).particle_profiles,ParticleLibrary())

    def test_all_seven_independent_profiles_roundtrip(self):
        for index,key in enumerate(SLOTS):
            self.assertTrue(self.doc.set_particle_profile(key,{'density':1.+index*.1,
                'tint':f'#{index*30:02X}AABB', 'lifetime':1.0+index*.15}))
        actual=ArenaSpec.from_dict(self.doc.data).particle_profiles
        self.assertEqual(len(actual.slots),7)
        self.assertEqual(tuple(k for k,v in actual.slots),SLOTS)
        self.assertEqual(actual.get('rain').density,1.6)
        self.assertEqual(actual.get('claim').tint,'#00AABB')
        self.assertEqual(ParticleLibrary.from_dict(actual.to_dict()),actual)

    def test_excessive_density_clamped_to_event_budget(self):
        for base,cap in ((42,65),(14,30),(0,200),(600,200)):
            count=ParticleStyle(density=2.).particle_count(base,cap)
            self.assertLessEqual(count,cap)
            self.assertGreaterEqual(count,0)
        self.assertEqual(ParticleStyle(density=0).particle_count(50,500),0)
        self.assertEqual(ParticleStyle().particle_count(42,100),42)

    def test_profile_speed_spread_and_color_influence_particles(self):
        p=ParticleStyle.from_dict({'speed':2.,'spread':.5,
                                    'tint':'#FF8000','opacity':.4})
        self.assertEqual(p.velocity((2.,3.,4.)),(2.,3.,8.))
        self.assertAlmostEqual(p.tint_color((1.,1.,1.,.9))[3],.36)
        self.assertAlmostEqual(p.tint_color((1.,1.,1.,.9))[1],128/255.)
        self.assertEqual(color_rgb('#000000'),(0.,0.,0.))
        self.assertEqual(ParticleStyle().tint_color((.1,.2,.3,.9)),(.1,.2,.3,.9))

    def test_rejects_nonfinite_bool_and_out_of_range_numbers(self):
        before=json.dumps(self.doc.data,sort_keys=True)
        for key,(low,high) in RANGES.items():
            for bad in (float('nan'),float('inf'),-float('inf'),True,False,low-.01,high+.01,'1'):
                with self.subTest(key=key,bad=bad):
                    with self.assertRaises(ValueError):self.doc.set_particle_profile('spark',{key:bad})
                    self.assertEqual(json.dumps(self.doc.data,sort_keys=True),before)

    def test_rejects_untrusted_json_version_and_unknown_slots(self):
        for data in ([], {'version':True}, {'version':99}, {'slots':[]},
                     {'slots':{'other':{}}}, {'path':'../../'},
                     {'slots':{'rain':{'shader':'import os'}}},
                     {'slots':{'claim':{'tint':'../../app'}}}):
            with self.subTest(data=data),self.assertRaises(ValueError):
                ParticleLibrary.from_dict(data)

    def test_rejects_invalid_colors_without_mutation(self):
        for color in ('red','FFFFFF','#FFF','#00FFDDFF','#AABBZZ',None,7):
            with self.subTest(color=color),self.assertRaises(ValueError):
                self.doc.set_particle_profile('claim',{'tint':color})
        self.assertFalse(self.doc.dirty)

    def test_undo_redo_reset_restore_profiles_and_keep_maps(self):
        self.assertTrue(self.doc.set_particle_profile('smoke',{'density':1.8,'size':.5}))
        self.assertFalse(self.doc.set_particle_profile('smoke',{'density':1.8,'size':.5}))
        self.assertTrue(self.doc.undo())
        self.assertEqual(ArenaSpec.from_dict(self.doc.data).particle_profiles,ParticleLibrary())
        self.assertTrue(self.doc.redo())
        self.assertEqual(ArenaSpec.from_dict(self.doc.data).particle_profiles.get('smoke').density,1.8)
        self.assertTrue(self.doc.set_particle_profile('smoke',None))
        self.assertEqual(ArenaSpec.from_dict(self.doc.data).particle_profiles,ParticleLibrary())

    def test_save_reload_and_terrain_materials_weather_persist(self):
        self.doc.set_particle_profile('rain',{'speed':1.5,'density':1.2})
        self.doc.set_particle_profile('flame',{'tint':'#FF8833'})
        self.doc.set_material('deck',{'texture':'grid'})
        self.doc.update_properties(scene_settings={'rain_enabled':True})
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'particle_test.json';self.doc.save(path)
            loaded=LevelDocument.load(path)
            self.assertEqual(loaded.data,self.doc.data)
            self.assertEqual(ArenaSpec.from_dict(loaded.data).scene_settings.rain_enabled,True)
            self.assertEqual(ArenaSpec.from_dict(loaded.data).materials.get('deck').texture,'grid')

    def test_lan_host_guest_map_uses_safe_particle_data(self):
        for key in SLOTS:self.doc.set_particle_profile(key,{'density':1.8,'spread':1.2,'opacity':.6})
        spec=ArenaSpec.from_dict(self.doc.data)
        sent=level_data(spec)
        self.assertLess(len(encode({'type':'level','data':sent})),MAX_FRAME)
        received=ArenaSpec.from_dict(json.loads(json.dumps(sent)))
        self.assertEqual(spec.particle_profiles,received.particle_profiles)
        self.assertEqual(spec.match_rules,received.match_rules)
        self.assertEqual(spec.grenade,received.grenade)
        self.assertEqual(spec.objects,received.objects)

    def test_does_not_mutate_authoritative_scoring_health_or_ai(self):
        baseline=Match(ArenaSpec.from_dict(self.doc.data))
        for key in SLOTS:self.doc.set_particle_profile(key,{'density':2.,'gravity':0.,'tint':'#E52A40'})
        decorated=Match(ArenaSpec.from_dict(self.doc.data))
        self.assertEqual(baseline.score,decorated.score)
        self.assertEqual(baseline.health[1],decorated.health[1])
        self.assertEqual(baseline.spec.match_rules,decorated.spec.match_rules)
        self.assertEqual(baseline.spec.powers,decorated.spec.powers)

    def test_demo_map_validates_with_six_effects_and_weather(self):
        data=json.loads((ROOT/'levels'/'particle_showcase.json').read_text(encoding='utf-8'))
        spec=ArenaSpec.from_dict(data)
        self.assertGreaterEqual(len(spec.particle_profiles.slots),6)
        self.assertTrue(spec.particles_enabled)
        self.assertTrue(spec.scene_settings.rain_enabled)
        self.assertTrue(spec.scene_settings.fire_enabled)

    def test_renderers_apply_profiles_but_preserve_existing_budgets(self):
        paint=(ROOT/'game/effects/paint.py').read_text(encoding='utf-8')
        cin=(ROOT/'game/effects/cinematic.py').read_text(encoding='utf-8')
        self.assertIn("self.profiles.get('grenade').particle_count",paint)
        self.assertIn("self.profiles.get('claim').particle_count",paint)
        self.assertIn("self.profiles.get('blast').particle_count",paint)
        self.assertIn('if len(self.particles)>=self.budget.sprites:',paint)
        self.assertIn("self.profiles.get('rain').density",cin)
        self.assertIn("if len(self.rain)>=self.budget['rain']",cin)
        self.assertIn("self.profiles.get('flame').particle_count",cin)
        self.assertIn("self.profiles.get('smoke').particle_count",cin)
        self.assertIn("self.profiles.get('spark').particle_count",cin)
        self.assertIn('self.profiles.get(\'rain\')',cin)

    def test_3d_preview_does_not_modify_authoritative_gameplay(self):
        src=(ROOT/'editor/scene3d.py').read_text(encoding='utf-8')
        self.assertIn("('j',self._test_grenade_particles)",src)
        self.assertIn("('k',self._test_claim_particles)",src)
        self.assertIn('self.particle_preview.grenade_detonation',src)
        self.assertIn('self.particle_preview.burst',src)
        self.assertNotIn('self.match.throw_grenade',src[src.index('    def _test_claim_particles'):src.index('    def _flush_rebuild')])

    def test_windows_builder_and_entrypoints_include_new_demo(self):
        src=(ROOT/'tools/windows_builder.py').read_text(encoding='utf-8')
        self.assertIn("Path('levels/particle_showcase.json')",src)
        self.assertIn('0.17.11.2',src)
        for name in ('BUILD_WINDOWS.bat','START_HERE.bat','RUN_EDITOR.bat'):
            self.assertTrue((ROOT/name).is_file())

    def test_preview_color_and_preset_data_are_safe(self):
        from editor.particle_window import preview_color, PRESETS
        self.assertEqual(preview_color('#FFFFFF','#FFFFFF',1.,0.),'#0D1A31')
        self.assertEqual(preview_color('#FFFFFF','#FFFFFF',1.,1.),'#FFFFFF')
        for preset in PRESETS.values():self.assertIsInstance(ParticleStyle.from_dict(preset),ParticleStyle)

    @unittest.skipUnless(os.environ.get('BCT_PARTICLE_GUI_TEST')=='1',
                         'Tk animation requires Xvfb or Windows desktop and BCT_PARTICLE_GUI_TEST=1')
    def test_real_tk_particle_window_preview_apply_reset(self):
        import tkinter as tk
        from editor.studio import Studio
        root=tk.Tk()
        try:
            app=Studio(root)
            app.open_particle_editor()
            editor=app._particle_window
            editor.pick('smoke')
            editor.vars['density'].set(1.75)
            editor.vars['tint'].set('#44AABB')
            editor.vars['lifetime'].set(1.8)
            for _ in range(7):root.update();time.sleep(.085)
            self.assertGreater(len(editor.canvas.find_withtag('preview')),5)
            self.assertLess(len(editor.canvas.find_withtag('preview')),140)
            self.assertEqual(editor.style().tint,'#44AABB')
            self.assertTrue(editor.apply())
            self.assertAlmostEqual(app.doc.data['particle_profiles']['slots']['smoke']['density'],1.75)
            editor.win.geometry('910x720')
            root.update()
            # Footer and color field must remain visible at minimum 720px height.
            self.assertGreater(editor.footer.winfo_height(),30)
            self.assertGreater(editor.color_entry.winfo_height(),12)
            self.assertLessEqual(editor.color_entry.winfo_rooty()+editor.color_entry.winfo_height(),
                                 editor.footer.winfo_rooty()+3)
            self.assertLessEqual(editor.footer.winfo_rooty()+editor.footer.winfo_height(),
                                 editor.win.winfo_rooty()+editor.win.winfo_height()+4)
            editor.reset()
            self.assertNotIn('smoke',app.doc.data['particle_profiles']['slots'])
            editor.win.destroy()
        finally:root.destroy()


if __name__=='__main__': unittest.main()
