"""0.17.8 cinematic editor: stable legacy maps, renderer data, camera and LAN."""
from __future__ import annotations
import copy
import json
import os
from pathlib import Path
import unittest
from game.territory.cinematic_settings import (CinematicSettings,cinematic_frame,PRESETS,HAZE_STYLES)
from editor.model import LevelDocument
from game.core.state import ArenaSpec, Match
from game.network.protocol import level_data,encode,decode,MAX_FRAME

ROOT=Path(__file__).resolve().parents[1]

class CinematicEditorTests(unittest.TestCase):
    def test_legacy_maps_default_to_off(self):
        legacy=json.loads((ROOT/'levels'/'island01.json').read_text('utf8'))
        legacy.pop('cinematic_settings',None)
        spec=ArenaSpec.from_dict(legacy)
        self.assertFalse(spec.cinematic_settings.enabled)
        self.assertEqual(spec.cinematic_settings.camera_fov,62.)
        self.assertFalse(spec.cinematic_settings.bloom_enabled)

    def test_all_presets_roundtrip(self):
        for key,patch in PRESETS.items():
            setting=CinematicSettings.from_dict(dict(CinematicSettings().to_dict(),**patch,enabled=True))
            self.assertEqual(CinematicSettings.from_dict(setting.to_dict()),setting,key)

    def test_haze_color_selection(self):
        for style in HAZE_STYLES:
            settings=CinematicSettings.from_dict(dict(enabled=True,haze_style=style))
            frame=cinematic_frame(settings,19.)
            self.assertEqual(len(frame['haze']),3)
            self.assertTrue(all(0<=v<=2 for v in frame['haze']))

    def test_nonfinite_and_type_confusions_rejected(self):
        for key,val in [('time_hour',float('nan')),('camera_fov',float('inf')),
                        ('cycle_seconds',True),('enabled',1),('bloom_enabled','yes'),
                        ('haze_strength',-1.),('camera_fov',110),('impact_shake',1.3),
                        ('sun_rotation',-181),('haze_style','../../shader'),
                        ('cycle_enabled',0),('arbitrary_script','print(1)')]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                CinematicSettings.from_dict({key:val})

    def test_only_dictionary_accepted(self):
        for v in ([], 42, 'bad'):
            with self.assertRaises(ValueError):CinematicSettings.from_dict(v)

    def test_solar_noon_twilight_night(self):
        s=CinematicSettings(enabled=True)
        noon=cinematic_frame(s,12)
        dusk=cinematic_frame(s,18)
        night=cinematic_frame(s,0)
        self.assertGreater(noon['direct'],dusk['direct'])
        self.assertGreater(dusk['direct'],night['direct'])
        self.assertGreater(noon['ambient'],night['ambient'])
        self.assertGreater(noon['sun_elevation'],night['sun_elevation'])
        self.assertTrue(all(0<=n<=1 for n in night['sky']))

    def test_hour_wrap_consistent(self):
        s=CinematicSettings(enabled=True)
        for h in (0,5.5,12,23.5):
            self.assertEqual(cinematic_frame(s,h),cinematic_frame(s,h+24))

    def test_bad_frame_data_rejected(self):
        with self.assertRaises(ValueError):cinematic_frame(CinematicSettings(),float('nan'))
        with self.assertRaises(ValueError):cinematic_frame(CinematicSettings(),15,(float('nan'),.1,.5))

    def test_editor_atomic_undo_redo(self):
        doc=LevelDocument.blank()
        orig=copy.deepcopy(doc.data)
        proposal=CinematicSettings.from_dict(dict(enabled=True,time_hour=22.7,
                          haze_style='violet',bloom_enabled=True)).to_dict()
        self.assertTrue(doc.set_cinematic_settings(proposal))
        self.assertFalse(doc.set_cinematic_settings(proposal))
        self.assertEqual(doc.data['cinematic_settings'],proposal)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.data,orig)
        self.assertTrue(doc.redo())
        self.assertEqual(doc.data['cinematic_settings'],proposal)

    def test_invalid_update_leaves_document(self):
        doc=LevelDocument.blank();orig=copy.deepcopy(doc.data)
        with self.assertRaises(ValueError):doc.set_cinematic_settings({'enabled':True,'camera_fov':500})
        self.assertEqual(doc.data,orig)
        self.assertFalse(doc.dirty)

    def test_save_load_roundtrip(self):
        import tempfile
        doc=LevelDocument.blank()
        doc.set_cinematic_settings(dict(enabled=True,bloom_enabled=True,cycle_enabled=True,time_hour=5.))
        with tempfile.TemporaryDirectory() as t:
            doc.save(Path(t)/'test.json')
            loaded=LevelDocument.load(Path(t)/'test.json')
            self.assertEqual(loaded.data['cinematic_settings'],doc.data['cinematic_settings'])
            self.assertTrue(loaded.validate())

    def test_network_map_preserves_cinematic(self):
        doc=LevelDocument.blank()
        doc.set_cinematic_settings({'enabled':True,'time_hour':21.1,'cycle_enabled':True})
        spec=ArenaSpec.from_dict(doc.data)
        transmitted=decode(encode({'type':'start','level':level_data(spec)}))
        self.assertLess(len(encode(transmitted)),MAX_FRAME)
        guest=ArenaSpec.from_dict(transmitted['level'])
        self.assertEqual(guest.cinematic_settings,spec.cinematic_settings)
        self.assertEqual(spec.scene_settings,guest.scene_settings)

    def test_invalid_network_map_rejected(self):
        spec=ArenaSpec.from_dict(LevelDocument.blank().data)
        payload=level_data(spec)
        payload['cinematic_settings']['bloom_intensity']=float('inf')
        with self.assertRaises(ValueError):ArenaSpec.from_dict(payload)

    def test_visual_only_simulation_unchanged(self):
        doc=LevelDocument.blank();a=ArenaSpec.from_dict(doc.data)
        doc.set_cinematic_settings({'enabled':True,'time_hour':18.,'camera_fov':74.,'bloom_enabled':True})
        b=ArenaSpec.from_dict(doc.data)
        ma=Match(a);mb=Match(b)
        for _ in range(12):
            ma.tick(1/60,{1:(1,0),2:(0,-1)})
            mb.tick(1/60,{1:(1,0),2:(0,-1)})
        self.assertEqual(ma.snapshot(),mb.snapshot())

    def test_shipped_showcase_valid(self):
        level=json.loads((ROOT/'levels'/'cinematic_showcase.json').read_text('utf8'))
        spec=ArenaSpec.from_dict(level)
        self.assertTrue(spec.cinematic_settings.enabled)
        self.assertTrue(spec.cinematic_settings.cycle_enabled)
        self.assertGreater(spec.scene_settings.fog_density,0)

    def test_runtime_and_export_connected(self):
        env=(ROOT/'game'/'territory'/'environment.py').read_text('utf8')
        arena=(ROOT/'game'/'territory'/'arena.py').read_text('utf8')
        cam=(ROOT/'game'/'camera'/'rig.py').read_text('utf8')
        builder=(ROOT/'tools'/'windows_builder.py').read_text('utf8')
        studio=(ROOT/'editor'/'studio.py').read_text('utf8')
        self.assertIn('CinematicLighting',env)
        self.assertIn('self.sun_node',arena)
        self.assertIn('self.cinematic.camera_fov',cam)
        self.assertIn("'editor.cinematic_window'",builder)
        self.assertIn('cinematic_showcase.json',builder)
        self.assertIn('open_cinematic_editor',studio)

    def test_network_clock_tracks_host_elapsed_not_wall_clock(self):
        from types import SimpleNamespace
        from game.territory.cinematic_lighting import CinematicLighting
        lighting=CinematicLighting.__new__(CinematicLighting)
        lighting.settings=CinematicSettings(enabled=True,cycle_enabled=True,cycle_seconds=180.)
        lighting.elapsed=0.
        lighting.arena=SimpleNamespace(base=SimpleNamespace(network_mode='client'),
                          session=SimpleNamespace(elapsed=51.25))
        calls=[]
        lighting._apply=lambda:calls.append(lighting.elapsed)
        lighting.update(.008)
        self.assertEqual(calls,[51.25])
        lighting.arena.session.elapsed=51.25
        lighting.update(.12)
        self.assertEqual(calls, [51.25,51.25])

    def test_editor_clock_advances_independently_of_match(self):
        from types import SimpleNamespace
        from game.territory.cinematic_lighting import CinematicLighting
        lighting=CinematicLighting.__new__(CinematicLighting)
        lighting.settings=CinematicSettings(enabled=True,cycle_enabled=True,cycle_seconds=60.)
        lighting.elapsed=9.
        lighting.arena=SimpleNamespace(base=SimpleNamespace())
        lighting._apply=lambda:None
        lighting.update(.1)
        self.assertAlmostEqual(lighting.elapsed,9.1)

    def test_builder_retains_original_assets(self):
        for model in ('Player.glb','Enemy.glb'):
            self.assertTrue((ROOT/'assets'/'models'/'robots'/model).exists())

    @unittest.skipUnless(os.environ.get('BCT_CINEMATIC_GUI_TEST')=='1','Needs Xvfb/Tk display')
    def test_tk_window_preview_and_save_controls(self):
        import tkinter as tk
        from editor.studio import Studio
        from editor.cinematic_window import CinematicWindow
        root=tk.Tk();root.geometry('1260x880')
        try:
            studio=Studio(root)
            panel=CinematicWindow(studio)
            root.update_idletasks();root.update()
            self.assertGreater(panel.canvas.winfo_width(),330)
            self.assertGreater(panel.canvas.winfo_height(),220)
            panel.preset('sunset')
            panel.time.set(19.1)
            panel.draw_preview()
            self.assertGreater(len(panel.canvas.find_all()),30)
            self.assertTrue(panel.fields['camera_fov'].winfo_ismapped())
            self.assertTrue(panel.selected_haze.image.width()>20)
            self.assertTrue(panel.apply())
            self.assertTrue(studio.doc.data['cinematic_settings']['enabled'])
            self.assertEqual(studio.doc.data['cinematic_settings']['time_hour'],19.1)
            panel.window.destroy()
        finally:
            try:root.destroy()
            except tk.TclError:pass

if __name__=='__main__': unittest.main()
