"""0.10: Persian 3D authoring, smooth movement and safe render pacing."""
from __future__ import annotations
import ast
from pathlib import Path
import unittest
from game.ui.rtl_widgets import compact_label_image, half_extents
from game.ui.localization import victory_name,difficulty_name,cooldown_label
from game.core.animation import damp,RunnerMotion
from game.core.performance import DecorativePacer
from game.core.state import Match
from game.core.resources import read_level

ROOT=Path(__file__).resolve().parents[1]


class PersianSceneTests(unittest.TestCase):
    def test_compact_label_keeps_full_long_toolbar_help(self):
        text='کلیدهای ۱ تا ۹ و ۰ و G: ابزارها | کلیک: طراحی | فلش‌ها: چرخش | چرخ ماوس: بزرگ‌نمایی'
        image=compact_label_image(text)
        self.assertGreater(image.width,1024)
        self.assertGreater(image.getbbox()[2],1024)

    def test_persian_pixels_nontransparent(self):
        for phrase in ('مانع','حذف شیء','شروع نارنجی','امتیاز دوبرابر','درجه سختی: متوسط'):
            img=compact_label_image(phrase)
            self.assertGreater(img.width,20)
            self.assertGreater(img.getchannel('A').getextrema()[1],100)

    def test_label_fit_preserves_ratio_and_width(self):
        for phrase in ('مانع','ورود به مسابقه','راهنمای کنترل ربات‌ها'):
            w,h=half_extents(phrase,.24,.037)
            im=compact_label_image(phrase)
            self.assertLessEqual(w,.24+1e-9)
            self.assertLessEqual(h,.037+1e-9)
            self.assertAlmostEqual(w/h,im.width/im.height,places=4)

    def test_scene_editor_persian_not_native_onscreen_text(self):
        source=(ROOT/'editor/scene3d.py').read_text(encoding='utf-8')
        tree=ast.parse(source)
        assigns=[n for n in ast.walk(tree) if isinstance(n,ast.Assign)
                 and any(isinstance(t,ast.Name) and t.id=='LABELS' for t in n.targets)]
        self.assertEqual(len(assigns),1)
        labels=ast.literal_eval(assigns[0].value)
        self.assertEqual(len(labels),11)
        self.assertTrue(all(any('\u0600'<=c<='\u06ff' for c in l) for l in labels))
        self.assertNotIn('OnscreenText(',source)
        self.assertNotIn('Scene Designer 0.8',source)
        self.assertIn('rtl_button(',source)
        self.assertIn('rtl_image(',source)

    def test_new_localized_lobby_text(self):
        source=(ROOT/'game/ui/interface.py').read_text(encoding='utf-8')
        for phrase in ('دونفره محلی','تک‌نفره با رایانه','ساخت اتاق شبکه',
                       'جست‌وجوی میزبان','بمب رنگی'):
            self.assertIn(phrase,source)
        for old in ('LOCAL 2P','SOLO VS AI','HOST LAN','RULE: '):
            self.assertNotIn(old,source)

    def test_victory_names_and_cooldown_are_persian(self):
        self.assertEqual(victory_name('survival'),'نبرد بقا و طوفان')
        self.assertEqual(difficulty_name('hard'),'سخت')
        self.assertEqual(cooldown_label(0),'آماده')
        self.assertIn('ثانیه',cooldown_label(5.2))

    def test_session_quality_control_is_explicit(self):
        from game.ui.localization import graphics_name
        self.assertEqual(graphics_name('balanced'),'متعادل')
        self.assertEqual(graphics_name('high'),'بالا')
        app=(ROOT/'game/app.py').read_text(encoding='utf-8')
        ui=(ROOT/'game/ui/interface.py').read_text(encoding='utf-8')
        self.assertIn('def lobby_quality(self)',app)
        self.assertIn("'graphics_quality'",app)
        self.assertIn('self.app.lobby_quality',ui)
        self.assertIn('کیفیت:',ui)

    def test_ownership_bar_never_changes_score_rules(self):
        source=(ROOT/'game/ui/interface.py').read_text(encoding='utf-8')
        self.assertIn('self.ownership_blue',source)
        self.assertIn('self.ownership_orange',source)
        self.assertIn('total=max(1,match.score[1]+match.score[2])',source)
        self.assertNotIn('match.score[1]=',source)

    def test_builder_really_smokes_persian_3d_palette(self):
        code=(ROOT/'main.py').read_text(encoding='utf-8')
        self.assertIn("'Persian 3D authoring palette missing'",code)
        self.assertIn("'Persian 3D font raster unavailable'",code)
        self.assertIn('editor._flush_rebuild()',code)
        self.assertIn('SCENE3D_SMOKE_PASS',code)


class VisualPolishTests(unittest.TestCase):
    def test_damping_is_frame_rate_independent(self):
        one=0.;many=0.
        for _ in range(60):one=damp(one,1,1/60)
        for _ in range(30):many=damp(many,1,1/30)
        self.assertAlmostEqual(one,many,places=10)
        self.assertTrue(0<one<1)

    def test_damping_rejects_invalid_dt(self):
        for value in (-.01,.3,float('nan')):
            with self.subTest(value=value),self.assertRaises(ValueError):damp(0,1,value)

    def test_runner_blends_idle_and_walking(self):
        runner=RunnerMotion()
        idle=runner.advance(.02,False)
        self.assertEqual(idle['activity'],0)
        for _ in range(18):moving=runner.advance(1/60,True)
        self.assertGreater(moving['activity'],.9)
        self.assertLessEqual(abs(moving['leg_angle']),27)
        for _ in range(40):idle=runner.advance(1/60,False)
        self.assertLess(idle['activity'],.05)

    def test_runner_boost_has_faster_stride_without_moving_position(self):
        slow=RunnerMotion(activity=1)
        fast=RunnerMotion(activity=1)
        a=slow.advance(.02,True,slowed=True)
        b=fast.advance(.02,True,boosted=True)
        self.assertGreater(fast.stride,slow.stride)
        self.assertTrue(-27<=a['leg_angle']<=27)
        self.assertTrue(-27<=b['leg_angle']<=27)

    def test_background_pacer_uses_capped_decoration_rate(self):
        pacer=DecorativePacer(25)
        emitted=[pacer.advance(1/100) for _ in range(100)]
        self.assertEqual(sum(v>0 for v in emitted),25)
        self.assertAlmostEqual(sum(emitted),1.,places=6)

    def test_background_pacer_never_skips_authoritative_match(self):
        match=Match(read_level('island01.json'))
        pacer=DecorativePacer(24)
        for _ in range(60):
            match.tick(1/60)
            pacer.advance(1/60)
        self.assertAlmostEqual(match.elapsed,1.,places=7)
        self.assertEqual(match.score,{1:1,2:1})

    def test_pacer_rejects_bad_input(self):
        for bad in (-1,float('nan')):
            with self.assertRaises(ValueError):DecorativePacer().advance(bad)
        for bad in (0,200,float('nan')):
            with self.assertRaises(ValueError):DecorativePacer(bad)

    def test_editor_rebuilds_are_batched_not_per_brush(self):
        source=(ROOT/'editor/scene3d.py').read_text(encoding='utf-8')
        paint=source.split('    def paint_cell(',1)[1].split('    def undo(',1)[0]
        self.assertIn('self._world_dirty=True',paint)
        self.assertNotIn('self._build_world()',paint)
        self.assertIn('self._flush_rebuild()',source)
        self.assertIn('if self._world_dirty and self._rebuild_elapsed>=.095',source)

    def test_quality_limited_environment_with_weather_preserved(self):
        source=(ROOT/'game/territory/environment.py').read_text(encoding='utf-8')
        self.assertIn('DecorativePacer(30 if self.high_quality else 24)',source)
        self.assertIn('self.water.update(dt)',source)
        self.assertIn('self.cinematic.update(dt)',source)
        self.assertIn("self._ambient_wisps()",source)


if __name__=='__main__':unittest.main()
