"""Regression for rasterized Persian labels in the standalone game exporter."""
from __future__ import annotations
import os
from pathlib import Path
import unittest


class ExportPersianRegression(unittest.TestCase):
    def test_dialog_never_feeds_visual_order_persian_to_tk_text(self):
        root=Path(__file__).resolve().parents[1]
        source=(root/'editor'/'export_window.py').read_text(encoding='utf-8')
        self.assertNotIn('text=display_text(',source)
        self.assertNotIn('from editor.persian_text import display_text',source)
        for required in ('self.studio._label(', 'self.studio._rtl_icon(',
                         'self.studio._variable_label(', 'self.map_list',
                         "justify='right' if variable is self.title else 'left'"):
            self.assertIn(required,source)

    @unittest.skipUnless(os.environ.get('BCT_EXPORT_GUI_TEST')=='1',
                         'Manual live Tk test requires display and BCT_EXPORT_GUI_TEST=1')
    def test_live_persian_images_title_preview_and_build_log_visible(self):
        import tkinter as tk
        from editor.studio import Studio
        from editor.export_window import GameExportWindow
        root=tk.Tk()
        try:
            editor=Studio(root)
            dialog=GameExportWindow(editor)
            root.update()
            self.assertTrue(dialog.build_button.cget('image'))
            self.assertTrue(dialog.title_preview.cget('image'))
            self.assertTrue(dialog.status_label.cget('image'))
            self.assertEqual(dialog.title.get(),'جنگ قلمرو رنگی بهزاد')
            dialog.title.set('بازی رنگی — Color Game 2026')
            dialog.status.set('آزمون فارسی موفق بود')
            root.update()
            self.assertTrue(dialog.title_preview.image)
            self.assertTrue(dialog.status_label.image)
            self.assertEqual(dialog.title.get(),'بازی رنگی — Color Game 2026')
            self.assertTrue(dialog.map_list.winfo_ismapped())
            self.assertTrue(dialog.progress.winfo_ismapped())
            self.assertTrue(dialog.log.winfo_ismapped())
            self.assertLessEqual(dialog.log.winfo_rooty()+dialog.log.winfo_height(),
                                 dialog.window.winfo_rooty()+dialog.window.winfo_height()+8)
        finally:
            root.destroy()


if __name__=='__main__':
    unittest.main()
