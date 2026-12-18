from PIL import Image, ImageDraw
import unittest
from game.core.visual_check import arena_pixel_coverage


class VisualCheckTests(unittest.TestCase):
    def test_blank_game_fails_coverage(self):
        image = Image.new('RGB', (600, 400), (24,33,69))
        self.assertLess(arena_pixel_coverage(image), .16)

    def test_visible_colored_arena_passes_coverage(self):
        image = Image.new('RGB', (600, 400), (24,33,69))
        draw = ImageDraw.Draw(image)
        for y in range(120,310,24):
            for x in range(100,500,24):
                c = (40,180,235) if (x//24+y//24)%2==0 else (238,130,44)
                draw.rectangle((x,y,x+21,y+21),fill=c)
        self.assertGreater(arena_pixel_coverage(image), .16)

if __name__ == '__main__':unittest.main()
