"""0.17.8 performance instrumentation, safe LOD, export and Persian GUI tests."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from game.core.optimization import (OptimizationSettings, CpuLoopSampler,
    read_performance_report, save_optimization, gpu_identity, runtime_diagnostics)
from game.core.benchmark import FrameTiming
from game.core.fps_comparison import compare_reports
from editor.model import LevelDocument
from tools.game_export import (ExportRequest, stage_resources,
                               write_game_integrity_manifest, verify_game_integrity_manifest)

ROOT=Path(__file__).resolve().parents[1]


class OptimizationTests(unittest.TestCase):
    def test_legacy_config_lod_disabled_by_default(self):
        defaults=OptimizationSettings.from_dict(None)
        self.assertFalse(defaults.lod_enabled)
        self.assertTrue(defaults.profile_cpu)
        self.assertEqual(defaults.lod_near_distance,60.)
        self.assertEqual(OptimizationSettings.from_dict(defaults.to_dict()),defaults)

    def test_invalid_lod_configuration_never_accepted(self):
        for value in (None, float('nan'),float('inf'), -50,0,19.99,220.01,500,True,'40'):
            with self.subTest(value=value),self.assertRaises(ValueError):
                OptimizationSettings.from_dict({'lod_near_distance':value})
        for key in ('lod_enabled','profile_cpu'):
            for v in (0,1,'true',None):
                with self.subTest(key=key,v=v),self.assertRaises(ValueError):
                    OptimizationSettings.from_dict({key:v})
        with self.assertRaises(ValueError):OptimizationSettings.from_dict({'script':'do evil'})
        with self.assertRaises(ValueError):OptimizationSettings.from_dict([])

    def test_atomic_config_update_preserves_other_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'game.json'
            original={'graphics_quality':'balanced','vsync':True,'music_volume':.7}
            path.write_text(json.dumps(original),encoding='utf-8')
            profile=OptimizationSettings(True,70.,False)
            save_optimization(path,original,profile)
            new=json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(new['graphics_quality'],'balanced')
            self.assertEqual(new['music_volume'],.7)
            self.assertEqual(new['optimization'],profile.to_dict())
            self.assertFalse((Path(tmp)/'game.json.tmp').exists())

    def test_bad_save_never_replaces_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'game.json';path.write_text('{"version":"safe"}',encoding='utf-8')
            before=path.read_bytes()
            with self.assertRaises(ValueError):
                save_optimization(path,{'version':'safe'},'bad')
            self.assertEqual(path.read_bytes(),before)

    def test_cpu_samples_are_measured_only_while_recording(self):
        cpu=CpuLoopSampler(limit=60)
        cpu.add(.02)
        self.assertEqual(cpu.summary()['samples'],0)
        cpu.start()
        for ms in (10,11,12,30):cpu.add(ms/1000.)
        cpu.add(float('nan'))
        cpu.add(-.5)
        cpu.stop()
        cpu.add(.9)
        summary=cpu.summary()
        self.assertEqual(summary['samples'],4)
        self.assertEqual(summary['max_ms'],30)
        self.assertAlmostEqual(summary['mean_ms'],15.75)
        cpu.start()
        self.assertEqual(cpu.summary()['samples'],0)

    def test_gpu_counters_not_fabricated(self):
        class FakeGSG:
            def getDriverRenderer(self):return 'GPU TEST'
            def getDriverVendor(self):return 'TEST VENDOR'
        class FakeWin:
            def getGsg(self):return FakeGSG()
        class FakeApp:
            win=FakeWin()
            world=None
            game_settings={'optimization':{'lod_enabled':True,'lod_near_distance':60.,'profile_cpu':True}}
        info=gpu_identity(FakeApp())
        self.assertEqual(info['renderer'],'GPU TEST')
        self.assertIsNone(info['gpu_render_ms'])
        self.assertIsNone(info['gpu_utilization_percent'])
        self.assertIsNone(info['vram_usage_mb'])
        diag=runtime_diagnostics(FakeApp(),CpuLoopSampler())
        self.assertIsNone(diag['scene_geometry']['geom_nodes'])
        self.assertTrue(diag['optimization']['lod_enabled'])

    def test_frame_report_extra_data_and_legacy_compatibility(self):
        class Dummy:
            win=None
            world=None
            game_settings={}
        with tempfile.TemporaryDirectory() as tmp:
            a=Path(tmp)/'normal.json';b=Path(tmp)/'diagnostic.json'
            timing=FrameTiming();timing.start()
            for _ in range(400):timing.sample(1/60.)
            timing.save(a,quality='balanced',level_name='test',resolution=(1280,720))
            diag=runtime_diagnostics(Dummy(),CpuLoopSampler())
            timing.save(b,quality='balanced',level_name='test',resolution=(1280,720),diagnostics=diag)
            old=read_performance_report(a);new=read_performance_report(b)
            self.assertNotIn('diagnostics',old)
            self.assertEqual(new['diagnostics']['format'],'BCT-DIAGNOSTICS-1')
            self.assertEqual(compare_reports(a,b)['avg_fps_change_percent'],0)
            with self.assertRaises(ValueError):timing.save(b,quality='balanced',level_name='test',resolution=(1280,720),diagnostics={'bad':'x'})

    def test_reject_tampered_profile_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'report.json'
            for payload in ({'format':'other','frames':400},
                 {'format':'BCT-FPS-1','frames':True},
                 {'format':'BCT-FPS-1','frames':400,'avg_fps':float('nan'), 'low_1pct_fps':30,'p95_frame_ms':10},
                 {'format':'BCT-FPS-1','frames':400,'avg_fps':50},
                 {'format':'BCT-FPS-1','frames':400,'avg_fps':50,'low_1pct_fps':25,'p95_frame_ms':20,'diagnostics':{'bad':'x'}}):
                with self.subTest(payload=payload),self.assertRaises(ValueError):
                    p.write_text(json.dumps(payload),encoding='utf-8');read_performance_report(p)

    def test_lod_is_visual_only_and_preserves_rules(self):
        from game.core.state import ArenaSpec,Match
        spec=ArenaSpec.from_dict(LevelDocument.blank().data)
        a=Match(spec);b=Match(spec)
        for _ in range(8):
            a.tick(1/60,{1:(1,0),2:(0,1)})
            b.tick(1/60,{1:(1,0),2:(0,1)})
        self.assertEqual(a.snapshot(),b.snapshot())
        arena=(ROOT/'game/territory/arena.py').read_text(encoding='utf-8')
        self.assertIn('LODNode(',arena)
        self.assertIn("options.lod_enabled",arena)
        self.assertIn("self.editor_object_nodes[(col,row)]=parent",arena)
        self.assertNotIn('setLOD(', (ROOT/'game/core/state.py').read_text(encoding='utf-8'))

    def test_export_retains_optimization_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'payload'
            request=ExportRequest('Color Territory','ColorTest',
                    (ROOT/'levels/island01.json',))
            stage_resources(request,path)
            staged=json.loads((path/'config/game.json').read_text(encoding='utf-8'))
            self.assertEqual(staged['optimization'],
                 json.loads((ROOT/'config/game.json').read_text(encoding='utf-8'))['optimization'])

    def test_release_integrity_detects_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'Game';root.mkdir()
            (root/'MyGame.exe').write_bytes(b'fake compiled bytes')
            (root/'_internal').mkdir()
            (root/'_internal'/'texture.png').write_bytes(b'fake pixels')
            receipt=write_game_integrity_manifest(root,{'exe_name':'MyGame'})
            self.assertTrue(receipt.is_file())
            self.assertEqual(verify_game_integrity_manifest(root),2)
            (root/'_internal'/'texture.png').write_bytes(b'corrupted')
            with self.assertRaisesRegex(ValueError,'mismatch'):
                verify_game_integrity_manifest(root)

    def test_release_integrity_rejects_unknown_new_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'Game';root.mkdir()
            (root/'MyGame.exe').write_bytes(b'one')
            write_game_integrity_manifest(root,{'exe_name':'MyGame'})
            (root/'extraneous.bin').write_bytes(b'extra')
            with self.assertRaisesRegex(ValueError,'content mismatch'):
                verify_game_integrity_manifest(root)

    def test_editor_and_builder_hooks(self):
        studio=(ROOT/'editor/studio.py').read_text(encoding='utf-8')
        self.assertIn('open_performance_editor',studio)
        self.assertIn("<Control-Shift-O>",studio)
        builder=(ROOT/'tools/windows_builder.py').read_text(encoding='utf-8')
        self.assertIn("'editor.performance_window'",builder)
        app=(ROOT/'game/app.py').read_text(encoding='utf-8')
        self.assertIn('runtime_diagnostics(self,self.cpu_profile)',app)
        self.assertIn('self.frame_timing.sample(real_dt)',app)
        self.assertIn('self._tick(task)',app)


@unittest.skipUnless(os.environ.get('BCT_OPT_GUI_TEST')=='1','Real Tk window requires display and BCT_OPT_GUI_TEST=1')
class OptimizationGuiTests(unittest.TestCase):
    def test_live_window_settings_and_real_report(self):
        import tkinter as tk
        from editor.studio import Studio
        from editor.performance_window import PerformanceWindow
        root=tk.Tk(); root.geometry('1260x830+0+0')
        # Avoid changing user's real project config; this is a virtual display test.
        try:
            studio=Studio(root)
            window=PerformanceWindow(studio)
            root.update()
            self.assertTrue(window.window.winfo_exists())
            self.assertGreater(window.canvas.winfo_width(),250)
            window.lod_enabled.set(True)
            window.near_distance.set('75')
            self.assertEqual(window._candidate().lod_near_distance,75)
            with tempfile.TemporaryDirectory() as tmp:
                cfg=Path(tmp)/'game.json'
                cfg.write_text(json.dumps(window.config),encoding='utf-8')
                window.config_path=cfg
                self.assertTrue(window.save_settings())
                self.assertTrue(json.loads(cfg.read_text(encoding='utf-8'))['optimization']['lod_enabled'])
            window.window.destroy()
            root.update()
        finally:
            root.destroy()

if __name__=='__main__':unittest.main()
