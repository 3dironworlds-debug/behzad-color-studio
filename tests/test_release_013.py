"""Version 0.13 acceptance: optional rig pipeline, LAN E2E, real frame QA."""
from __future__ import annotations
import json
from pathlib import Path
import tempfile
import unittest
from game.player.rigged_assets import load_manifest
from game.player.animation_layers import MotionAccents
from game.core.gpu_smoke import validate_render_report
from game.network.gameplay_check import local_roundtrip
from game.territory.material_profiles import configure_material, PROFILES

ROOT=Path(__file__).resolve().parents[1]

class OptionalActorPipelineTests(unittest.TestCase):
    def _write(self,folder,data):
        (folder/'manifest.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')

    def test_default_game_has_supplied_characters(self):
        rigs=load_manifest(ROOT/'assets/models/robots')
        self.assertEqual(set(rigs),{1,2})
        self.assertTrue(all(r.embedded for r in rigs.values()))

    def test_missing_manifest_is_safe(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(load_manifest(Path(temp)),{})

    def test_valid_manifest_with_real_asset_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/'characters').mkdir()
            for file in ('robot.bam','idle.bam','run.bam'):
                (root/'characters'/file).write_bytes(b'placeholder-for-Panda-actor-test')
            self._write(root,{'version':1,'runners':{'blue':{'model':'characters/robot.bam',
                'clips':{'idle':'characters/idle.bam','run':'characters/run.bam'},
                'scale':1.,'forward_offset':180}}})
            rig=load_manifest(root)[1]
            self.assertEqual(rig.scale,1.)
            self.assertEqual(set(rig.clips),{'idle','run'})
            self.assertEqual(rig.forward_offset,180.)

    def test_path_traversal_and_drive_escape_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'robot.bam').touch();(root/'idle.bam').touch()
            for bad in ('../robot.bam','c:/outside.bam','/absolute.bam','sub/../../robot.bam'):
                self._write(root,{'version':1,'runners':{'blue':{
                    'model':bad,'clips':{'idle':'idle.bam','run':'idle.bam'}}}})
                with self.subTest(path=bad),self.assertRaises((ValueError,FileNotFoundError)):
                    load_manifest(root)

    def test_invalid_scale_nan_and_clip_syntax_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'robot.bam').touch();(root/'idle.bam').touch()
            data={'version':1,'runners':{'orange':{'model':'robot.bam','clips':{
                'idle':'idle.bam','run':'idle.bam'},'scale':float('nan')}}}
            self._write(root,data)
            with self.assertRaises(ValueError):load_manifest(root)
            data['runners']['orange']['scale']=1
            del data['runners']['orange']['clips']['run']
            self._write(root,data)
            with self.assertRaises(ValueError):load_manifest(root)

    def test_models_stay_visual_only_and_cleanup(self):
        source=(ROOT/'game/player/robot.py').read_text(encoding='utf-8')
        app=(ROOT/'game/app.py').read_text(encoding='utf-8')
        self.assertIn('try_attach_actor(self.root, number)',source)
        self.assertIn('self.skinned_actor.cleanup()',source)
        self.assertIn('runner.release()',app)

class MaterialWorkflowTests(unittest.TestCase):
    def test_profiles_bounded_and_real(self):
        self.assertEqual(set(PROFILES),{'ceramic','visor','deck'})
        self.assertTrue(all(0<=p.metallic<=1 and .04<=p.roughness<=1 for p in PROFILES.values()))

    def test_metalness_only_applied_in_high_quality(self):
        class MaterialMock:
            def __init__(self):self.calls=[]
            def setShininess(self,v):self.calls.append(('shine',v))
            def setSpecular(self,v):self.calls.append(('specular',v))
            def setMetallic(self,v):self.calls.append(('metallic',v))
            def setRoughness(self,v):self.calls.append(('roughness',v))
        balanced=MaterialMock();high=MaterialMock()
        configure_material(balanced,'deck','balanced')
        configure_material(high,'deck','high')
        self.assertFalse(any(item[0]=='metallic' for item in balanced.calls))
        self.assertTrue(any(item[0]=='metallic' for item in high.calls))
        self.assertTrue(any(item[0]=='roughness' for item in high.calls))

    def test_material_inputs_fail_on_unknown_tier(self):
        with self.assertRaises(ValueError):configure_material(None,'visor','ultra')

class CinematicMotionTests(unittest.TestCase):
    def test_anticipation_and_landing_fade(self):
        m=MotionAccents()
        start=m.step(.033,True,40.)
        self.assertLess(start['turn_bank'],0)
        m.step(.033,True,0)
        landed=m.step(.033,False,0)
        self.assertLess(landed['landing_bob'],0)
        for _ in range(150):landed=m.step(.033,False,0)
        self.assertAlmostEqual(landed['landing_bob'],0.,places=5)

    def test_repeatable_frame_independent_leans(self):
        a=MotionAccents();b=MotionAccents()
        for _ in range(10):a.step(.01,True,0)
        b.step(.1,True,0)
        self.assertAlmostEqual(a.forward_lean,b.forward_lean,places=6)

    def test_rejects_nan_or_invalid_dt(self):
        for dt,angle in ((-.1,0),(.3,0),(.1,float('nan'))):
            with self.assertRaises(ValueError):MotionAccents().step(dt,True,angle)

class GraphicsRuntimeReportTests(unittest.TestCase):
    def test_rejects_fabricated_or_partial_metrics(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'report.json'
            for report in ({}, {'format':'BCT-GPU-SMOKE-1','quality':'high',
                'frames':0,'avg_fps':120,'resolution':[1280,720]},
                {'format':'BCT-GPU-SMOKE-1','quality':'high',
                 'frames':120,'avg_fps':0,'resolution':[1280,720]}):
                path.write_text(json.dumps(report),encoding='utf-8')
                with self.assertRaises(ValueError):validate_render_report(path,quality='high')

    def test_report_verifies_tier_and_real_frames(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'report.json'
            path.write_text(json.dumps({'format':'BCT-GPU-SMOKE-1','quality':'high',
                 'frames':120,'avg_fps':52.4,'resolution':[1600,900]}),encoding='utf-8')
            self.assertEqual(validate_render_report(path,quality='high')['frames'],120)
            with self.assertRaises(ValueError):validate_render_report(path,quality='balanced')

    def test_builder_rejects_missing_runtime_metrics(self):
        source=(ROOT/'tools/windows_builder.py').read_text(encoding='utf-8')
        self.assertIn('--smoke-metrics',source)
        self.assertIn('validate_render_report(metrics',source)

class LanGameProtocolE2ETests(unittest.TestCase):
    def test_actual_two_socket_host_authoritative_gameplay(self):
        result=local_roundtrip()
        self.assertTrue(result['host']['inputs_received'])
        self.assertGreaterEqual(result['guest']['snapshots_applied'],2)
        self.assertTrue(result['guest']['score_validated'])
        self.assertTrue(result['host']['score_validated'])

    def test_two_computer_probe_scripts_exist(self):
        for filename in ('LAN_GAMEPLAY_SELFTEST.bat','LAN_GAMEPLAY_HOST.bat','LAN_GAMEPLAY_GUEST.bat'):
            self.assertTrue((ROOT/filename).is_file())

if __name__=='__main__':unittest.main()
