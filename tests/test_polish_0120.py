"""Version 0.12 acceptance: deterministic, real transformations and telemetry."""
from __future__ import annotations
import json
import math
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from PIL import Image
from game.core.visual_polish import smoothstep,secondary_pose
from game.core.fps_comparison import compare_reports
from game.territory.lighting_quality import shadow_budget
from game.territory.water import _fallback_color
from game.territory.water_settings import WaterSettings
from game.network.diagnostics import probe,serve_one

ROOT=Path(__file__).resolve().parents[1]

class ShadowBudgetTests(unittest.TestCase):
    def test_balanced_has_zero_shadow_casters(self):
        b=shadow_budget('balanced',14,10,1.9)
        self.assertFalse(b.enabled)
        self.assertEqual(b.map_size,0)

    def test_high_budget_fits_nonsquare_map(self):
        b=shadow_budget('high',14,10,1.9)
        self.assertTrue(b.enabled)
        self.assertEqual(b.map_size,2048)
        self.assertGreater(b.film_width,b.film_height)
        self.assertLess(b.film_width,100)

    def test_shadow_inputs_validated(self):
        for args in [('extreme',14,10,2),('high',1,10,2),('high',14,10,float('nan'))]:
            with self.subTest(args=args),self.assertRaises(ValueError):shadow_budget(*args)

    def test_shadow_texture_is_real_transparent_gradient(self):
        with Image.open(ROOT/'assets/textures/soft_contact_shadow.png') as im:
            rgba=im.convert('RGBA')
            self.assertGreaterEqual(im.width,64)
            self.assertEqual(rgba.getpixel((0,0))[3],0)
            self.assertGreater(rgba.getpixel((im.width//2,im.height//2))[3],60)

    def test_runtime_enables_shader_generator_only_for_high(self):
        code=(ROOT/'game/territory/arena.py').read_text(encoding='utf-8')
        self.assertIn('if budget.enabled:',code)
        self.assertIn('self.root.setShaderAuto()',code)
        self.assertIn('sun.setShadowCaster(False)',code)

class AnimationPolishTests(unittest.TestCase):
    def test_smoothstep_endpoints(self):
        self.assertEqual(smoothstep(0,1,-2),0)
        self.assertEqual(smoothstep(0,1,4),1)
        self.assertAlmostEqual(smoothstep(0,1,.5),.5)

    def test_pose_stationary_has_breath_but_no_heel_lift(self):
        p=secondary_pose(1.,0.,.5)
        self.assertEqual(p.heel_lift_left,0)
        self.assertEqual(p.heel_lift_right,0)
        self.assertNotEqual(p.idle_breath,0)

    def test_stride_moves_alternating_foot(self):
        left=secondary_pose(math.pi/2,1.,1.)
        right=secondary_pose(3*math.pi/2,1.,1.)
        self.assertGreater(left.heel_lift_left,0)
        self.assertEqual(left.heel_lift_right,0)
        self.assertGreater(right.heel_lift_right,0)
        self.assertEqual(right.heel_lift_left,0)

    def test_boosted_lift_is_greater_than_normal(self):
        a=secondary_pose(math.pi/2,1.,2.)
        b=secondary_pose(math.pi/2,1.,2.,boosted=True)
        self.assertGreater(b.heel_lift_left,a.heel_lift_left)

    def test_pose_is_finite_for_motion_ranges(self):
        for phase in range(0,30):
            p=secondary_pose(phase/5,phase/30,phase/13)
            self.assertTrue(all(math.isfinite(x) for x in vars(p).values()))

    def test_pose_rejects_nan(self):
        with self.assertRaises(ValueError):secondary_pose(0,1,float('nan'))

    def test_visual_pieces_leave_gameplay_state_untouched(self):
        code=(ROOT/'game/player/robot.py').read_text(encoding='utf-8')
        self.assertIn('secondary_pose(',code)
        self.assertIn('self.contact_shadow.setColorScale',code)
        self.assertIn('self.contact_shadow.setPos(0,0,.025)',code)
        self.assertIn('self.pose.setH(model_heading(self.last_heading))',code)

class WaterPolishTests(unittest.TestCase):
    def test_foamy_near_shore_not_completely_white(self):
        s=WaterSettings.from_dict({'shader':False})
        near=_fallback_color(.18,20,0,1,s,.2,.1,1.)
        far=_fallback_color(.18,20,0,1,s,.2,.1,0.)
        self.assertTrue(all(0 <= v <= 1 for v in near))
        self.assertNotEqual(near,far)
        self.assertLess(max(near[:3]),.98)

    def test_water_settings_remain_backward_compatible(self):
        w=WaterSettings.from_dict({})
        self.assertEqual(w.to_dict()['palette'],'ocean')

class ReportComparisonTests(unittest.TestCase):
    def _write(self,root,name,**kw):
        payload={'format':'BCT-FPS-1','quality':'high','level':'prism_gardens',
                 'resolution':[1280,720],'frames':600,'avg_fps':60.,
                 'low_1pct_fps':45.,'p95_frame_ms':19.}
        payload.update(kw)
        p=root/name
        p.write_text(json.dumps(payload),encoding='utf-8')
        return p

    def test_compare_captured_values_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            before=self._write(root,'before.json')
            after=self._write(root,'after.json',avg_fps=66.,low_1pct_fps=49.5,p95_frame_ms=17.)
            result=compare_reports(before,after)
            self.assertEqual(result['avg_fps_change_percent'],10.0)
            self.assertEqual(result['low_1pct_change_percent'],10.0)
            self.assertLess(result['p95_frame_ms_change_percent'],0)

    def test_refuse_mismatched_quality_and_scene(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            before=self._write(root,'before.json')
            for field,val in [('quality','balanced'),('level','island01'),('resolution',[1920,1080])]:
                after=self._write(root,'after.json',**{field:val})
                with self.assertRaises(ValueError):compare_reports(before,after)

    def test_refuse_short_or_fabricated_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            before=self._write(root,'before.json')
            for setting in [{'frames':2},{'avg_fps':None},{'low_1pct_fps':0}]:
                after=self._write(root,'after.json',**setting)
                with self.assertRaises(ValueError):compare_reports(before,after)

class LanDiagnosticsTests(unittest.TestCase):
    def test_diagnostic_roundtrip_two_real_sockets_on_loopback(self):
        with socket.socket() as s:
            s.bind(('127.0.0.1',0))
            port=s.getsockname()[1]
        outcome={}
        def host():
            try:outcome['served']=serve_one(bind='127.0.0.1',port=port,timeout=4)
            except BaseException as exc:outcome['exception']=exc
        thread=threading.Thread(target=host,daemon=True)
        thread.start()
        # Small retry loop accounts for thread scheduling on overloaded CI.
        import time
        for attempt in range(20):
            try:
                result=probe('127.0.0.1',port=port,count=5,timeout=1)
                break
            except ConnectionRefusedError:
                if attempt==19:raise
                time.sleep(.03)
        thread.join(3)
        if 'exception' in outcome:raise outcome['exception']
        self.assertFalse(thread.is_alive())
        self.assertEqual(outcome['served'],5)
        self.assertEqual(result['samples'],5)
        self.assertNotIn('host',result)

    def test_probe_rejects_bad_inputs(self):
        for kw in ({'count':1},{'port':80},{'count':3,'timeout':0}):
            with self.assertRaises(ValueError):probe('127.0.0.1',**kw)

    def test_windows_scripts_are_present(self):
        for path in ('LAN_TEST_HOST.bat','LAN_TEST_CLIENT.bat','COMPARE_FPS_REPORTS.bat'):
            self.assertTrue((ROOT/path).is_file())

if __name__=='__main__':unittest.main()
