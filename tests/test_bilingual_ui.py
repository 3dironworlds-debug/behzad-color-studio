"""Presentation-only translations and live Tk smoke tests in both languages."""
import os
from pathlib import Path
import json
import unittest
from unittest.mock import patch
from game.ui.english_catalog import ENGLISH
from game.ui.language import tr, set_language, language, localized_ui_parts
from game.ui.textures import decode_ui_image
from editor.model import LevelDocument

ROOT=Path(__file__).resolve().parents[1]

class TranslationTests(unittest.TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ, {'BCT_LANGUAGE':'fa'})
        self.env.start();self.addCleanup(self.env.stop)

    def test_default_persian_and_language_selection(self):
        self.assertEqual(tr('ذخیره'),'ذخیره')
        set_language('en');self.assertEqual(language(),'en');self.assertEqual(tr('ذخیره'),'Save')
        self.assertEqual(tr('custom user title'),'custom user title')
        set_language('fa');self.assertEqual(tr('ذخیره'),'ذخیره')
        with self.assertRaises(ValueError):set_language('xx')

    def test_dynamic_captions(self):
        set_language('en')
        expected={'ستون 3  |  ردیف 4\nمانع':'Column 3  |  Row 4\nObstacle',
            'جان 30 / 100':'HP 30 / 100',
            'نسخهٔ 0.17.11.2':'Version 0.17.11.2',
            'میزبان: آماده  |  مهمان: در انتظار':'Host: Ready  |  Guest: Waiting',
            'نقشه: جزیره رنگ‌ها  |  زمان: 180 ثانیه':'Map: Color Island  |  Time: 180 seconds',
            'شارژ مجدد: 9 ثانیه':'Cooldown: 9 seconds'}
        for fa,en in expected.items():self.assertEqual(tr(fa),en)

    def test_static_texture_dimensions_and_language_paths(self):
        ui=ROOT/'assets'/'ui'
        english=sorted((ui/'en').glob('*.png'))
        self.assertEqual(len(english),34)
        for path in english:
            original=ui/path.name
            self.assertTrue(original.exists())
            self.assertEqual(decode_ui_image(path)[:2],decode_ui_image(original)[:2])
            self.assertEqual(localized_ui_parts(('ui',path.name)),('ui',path.name))
        set_language('en')
        for path in english:self.assertEqual(localized_ui_parts(('ui',path.name)),('ui','en',path.name))
        self.assertEqual(localized_ui_parts(('ui','powers','shield.png')),('ui','powers','shield.png'))
        self.assertEqual(localized_ui_parts(('branding','splash.jpg')),('branding','splash.jpg'))

    def test_map_state_and_original_title_not_modified(self):
        p=ROOT/'levels'/'island01.json';original=p.read_bytes();doc=LevelDocument.load(p)
        before=json.dumps(doc.data,ensure_ascii=False,sort_keys=True)
        set_language('en');self.assertEqual(tr(doc.data['title']),'Color Island')
        self.assertEqual(json.dumps(doc.data,ensure_ascii=False,sort_keys=True),before)
        self.assertEqual(p.read_bytes(),original)

    def test_catalog_templates_retain_placeholders(self):
        import re
        for key,value in ENGLISH.items():
            self.assertEqual(sorted(re.findall(r'\{\d+\}',key)),sorted(re.findall(r'\{\d+\}',value)))
            self.assertFalse(re.search('[\u0600-\u06ff]',value),key)

    @unittest.skipUnless(os.environ.get('BCT_BILINGUAL_GUI_TEST')=='1','Requires graphical Tk display')
    def test_real_english_and_persian_editor_windows(self):
        import tkinter as tk
        from editor.studio import Studio
        from editor.ai_window import AIWindow
        from editor.logic_window import LogicWindow
        from editor.terrain_window import TerrainWindow
        from editor.cinematic_window import CinematicWindow
        from editor.material_window import MaterialWindow
        from editor.physics_window import PhysicsWindow
        from editor.particle_window import ParticleWindow
        from editor.performance_window import PerformanceWindow
        from editor.character_window import CharacterWindow
        from editor.export_window import GameExportWindow
        for lang in ('fa','en'):
            set_language(lang);root=tk.Tk()
            try:
                studio=Studio(root);root.update()
                self.assertEqual(studio.fields['title'].get(),'جزیره رنگ‌ها')
                self.assertIn(tr('جزیره رنگ‌ها'),root.title())
                for cls,title in [(AIWindow,'ویرایشگر هوش مصنوعی | جنگ قلمرو رنگی بهزاد'),(LogicWindow,'ویرایشگر بصری منطق بازی — Behzad Color Studio'),(TerrainWindow,'زمین‌سازی اختصاصی — Behzad Color Studio'),(CinematicWindow,'نورپردازی و جلوه‌های سینمایی | جنگ قلمرو رنگی بهزاد'),(MaterialWindow,'ویرایشگر متریال و شیدر — Behzad Color Studio'),(PhysicsWindow,'فیزیک اجسام سه‌بعدی — Behzad Color Studio'),(ParticleWindow,'ویرایشگر سیستم ذرات — Behzad Color Studio'),(PerformanceWindow,'بهینه‌سازی و تحلیل عملکرد | جنگ قلمرو رنگی بهزاد'),(CharacterWindow,'ویرایشگر شخصیت و انیمیشن — Behzad Color Studio'),(GameExportWindow,'خروجی مستقل بازی برای ویندوز — Behzad Color Studio')]:
                    dialog=cls(studio);win=getattr(dialog,'window',None) or dialog.win
                    root.update();self.assertEqual(win.title(),tr(title));self.assertTrue(win.winfo_exists());win.destroy();root.update()
                self.assertEqual(studio.doc.data['title'],'جزیره رنگ‌ها')
            finally:root.destroy()
