import unittest
from pathlib import Path
from game.core.resources import resource, read_config

class AssetsTest(unittest.TestCase):
    def test_ui_images(self):
        for name in ('start','help','about','exit','again','menu','continue','back'):
            for state in ('normal','hover','pressed'):
                with self.subTest(name=name,state=state):
                    path=Path(resource('assets','ui',f'btn_{name}_{state}.png'))
                    self.assertTrue(path.is_file(),str(path))
                    self.assertEqual(path.read_bytes()[:8],b'\x89PNG\r\n\x1a\n')

    def test_branding_exists(self):
        for path in ('splash.jpg','icon.ico','logo.png'):
            self.assertTrue(Path(resource('assets','branding',path)).is_file())

    def test_audio_assets(self):
        for folder,name in [('music','color_sky_loop.wav'),('sounds','start.wav'),('sounds','claim_blue.wav')]:
            self.assertEqual(Path(resource('assets',folder,name)).read_bytes()[:4],b'RIFF')

    def test_config(self):
        c=read_config()
        self.assertEqual(c['window'],[1440,900])

if __name__=='__main__':unittest.main()
