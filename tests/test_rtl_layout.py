"""Catch the broken/mirrored Windows Persian interface from 0.2.0."""
import unittest
import unicodedata
from PIL import Image, ImageDraw, ImageFont
from editor.persian_text import display_text
from editor import studio


class PersianLayoutRegressionTests(unittest.TestCase):
    def test_persian_static_labels_use_visual_order_contextual_forms(self):
        for value in ('ابزارهای طراحی', 'پروژه جدید', 'ویژگی‌های نقشه',
                      'نمای طراحی زمین (ویرایش مستقیم)', 'حذف شیء'):
            shaped=display_text(value)
            self.assertNotEqual(shaped,value)
            self.assertTrue(any(0xFB50<=ord(ch)<=0xFEFF for ch in shaped),value)
            self.assertNotIn('\u200c',shaped)
            self.assertIn(' ',shaped) if ' ' in value else None

    def test_latin_runs_and_numbers_preserve_left_to_right_order(self):
        mixed=display_text('اجرای بازی F5 | پیش‌نمایش 3D')
        self.assertIn('F5',mixed)
        self.assertIn('3D',mixed)
        self.assertNotIn('5F',mixed)
        self.assertNotIn('D3',mixed)
        coords=display_text('ستون 10 | ردیف 4')
        self.assertIn('10',coords)
        self.assertIn('4',coords)

    def test_arabic_join_and_zwnj_is_stable(self):
        self.assertEqual(display_text('پیش‌نمایش'),display_text('پیش\u200cنمایش'))
        self.assertNotEqual(display_text('پیشنمایش'),display_text('پیش\u200cنمایش'))
        self.assertEqual(display_text('123 Panda3D'),'123 Panda3D')
        self.assertEqual(display_text(''),'')
        self.assertEqual(display_text('abc\ndef'),'abc\ndef')

    def test_basic_layout_supports_all_main_controls(self):
        path=studio.Studio._font_path(None)
        self.assertIsNotNone(path)
        font=ImageFont.truetype(path,16,layout_engine=ImageFont.Layout.BASIC)
        # Even when RAQM is absent, the glyphs can be drawn by BASIC.
        values=['ابزارهای طراحی','ویژگی‌های نقشه','اعمال تنظیمات',
                'پروژه جدید','باز کردن','ذخیره','بازگشت','تکرار',
                'پیش‌نمایش 3D','اجرای بازی F5',
                *studio.LABELS.values()]
        image=Image.new('RGB',(600,len(values)*28),'#11192e')
        draw=ImageDraw.Draw(image)
        for i,value in enumerate(values):
            text=display_text(value)
            draw.text((5,i*28),text,fill='white',font=font)
            self.assertGreater(draw.textbbox((0,0),text,font=font)[2],5)
        self.assertIsNotNone(image.getbbox())

    def test_editor_uses_basic_visual_text_not_double_bidi(self):
        import inspect
        text=inspect.getsource(studio.Studio._rtl_icon)
        self.assertIn('ImageFont.Layout.BASIC',text)
        self.assertIn('display_text(text)',text)
        self.assertNotIn("direction='rtl'",text.replace("# Images contain already visually ordered text: NEVER set direction='rtl'.",''))

    def test_no_growing_photo_reference_list(self):
        import inspect
        s=inspect.getsource(studio.Studio)
        self.assertNotIn('_image_refs.append',s)


if __name__=='__main__':
    unittest.main()
