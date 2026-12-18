"""UI texture decoding regression tests, do not require Panda3D or a GPU."""
from __future__ import annotations
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from game.core.resources import resource
from game.ui.textures import decode_ui_image

class TexturePipelineTest(unittest.TestCase):
    def test_every_ui_png_and_splash_decodes(self):
        images = sorted(Path(resource('assets','ui')).glob('*.png'))
        self.assertGreaterEqual(len(images), 25)
        images.append(Path(resource('assets','branding','splash.jpg')))
        for path in images:
            with self.subTest(asset=path.name):
                width,height,pixels = decode_ui_image(path)
                self.assertGreater(width,0)
                self.assertGreater(height,0)
                self.assertEqual(len(pixels),width*height*4)

    def test_channel_order_and_vertical_axis(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'colors.png'
            img=Image.new('RGBA',(2,2))
            img.putpixel((0,0),(255,0,0,255)) # top left red
            img.putpixel((0,1),(0,0,255,128)) # bottom left blue
            img.save(path)
            w,h,data=decode_ui_image(path)
            self.assertEqual((w,h),(2,2))
            self.assertEqual(data[:4], bytes((255,0,0,128))) # blue in BGRA
            self.assertEqual(data[8:12], bytes((0,0,255,255))) # red in BGRA

    def test_missing_image_reports_exact_path(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'lost.jpg'
            with self.assertRaisesRegex(FileNotFoundError, 'lost.jpg'):
                decode_ui_image(path)

    def test_broken_jpeg_fails_clearly(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'broken.jpg'
            path.write_bytes(b'not an image')
            with self.assertRaisesRegex(RuntimeError, 'Cannot decode UI image'):
                decode_ui_image(path)

if __name__=='__main__': unittest.main()
