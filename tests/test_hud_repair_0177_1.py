"""0.17.8 HUD regression checks: original icon assets and clear visual hierarchy."""
from __future__ import annotations
import hashlib
from pathlib import Path
import unittest
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
ORIGINAL_ICONS = {'airstrike': 'e0cc1460b6256ed6c3d1656c29e80346d9c4725670d60a0b7069b667cc698b4a', 'allies': 'bf0b40fa0ae9ffe248698adaa673c892f0cd905f7550e7b43c801c76d91ec33b', 'chain': '76372e45f49f877321fef0ad712b2a86adced063e21838fc9b8baa8d78c570fb', 'color_bomb': '2e571dbf7d485d371c2223193160b18b7b5b59d290ed9490c8b4f244df7847b1', 'dome': 'd8341f4672cba4679e898165bc4e3d73c85c76e954075f424c5db1d0cffec9a0', 'double': '0753d0c1297a075b0edc453a2ac2b26e99d1445f10aef4823d7c5d8ac93e2925', 'fountain': 'b21f53283534b5f75b47425cd8877800474d4f745cabed082280503dd44ec462', 'grenade': '4d7d75f466e22a45a199961f414a7299488d3328f99036d59af9da401bf569d1', 'missile': '1011ea949274203fd30a0fd7e28710e6c733197ab764d34188044a4639e76d99', 'orbital_laser': '84c03e2c654b6e03b733091f223ce22ce68bb1695b9489ecc587d10eb68dcd05', 'reclaim_wave': '3a07f0a88b04cfdfba65271dd4fc6add98a564cb9a43e914fd4a29f42dc6fc1c', 'shield': '10e86e81e78fa6c183f90603fd1e0a2bceef148893cbd35990b3e55696fa4d1b', 'speed': 'b5aa33be2e8d80e17834a509017e18deb98fb66362b0ad67fca9d1b190dc1a5f', 'spray': '68114c746419e31a8a1ce1115f1f145ccd7aee5a6d37d34f1286fd4d89464afb', 'tornado': 'f4a0750ba5902e5a49601852d66af6a05a61d1abf2ebe1a6de1a7ada61b1de0a', 'trap': 'a1fb82e6b3c0ecb5e02c91d9bb5a5fed1c9e3bfec7429b19a4f5c189e59d891b'}


class RestoredHUDTests(unittest.TestCase):
    def test_all_original_artwork_restored_byte_for_byte(self):
        folder=ROOT/'assets/ui/powers'
        for name,expected in ORIGINAL_ICONS.items():
            with self.subTest(name=name):
                path=folder/(name+'.png')
                self.assertTrue(path.is_file())
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected)
                with Image.open(path) as image:
                    self.assertEqual(image.size,(128,128))
                    self.assertEqual(image.mode,'RGBA')

    def test_no_redundant_hud_text_is_created_over_icons(self):
        source=(ROOT/'game/ui/interface.py').read_text(encoding='utf-8')
        self.assertNotIn('self.power_status=ChangeablePersianCaption',source)
        self.assertNotIn('self.cooldowns=ChangeablePersianCaption',source)
        self.assertNotIn('self.help_compact=ChangeablePersianCaption',source)
        self.assertIn('self.power_tooltip_panel.hide()',source)
        self.assertIn("kind+'.png'",source)
        self.assertIn('self.power_tabs.append((category,tab))',source)
        self.assertIn('self.power_buttons.append((team,kind,icon,bar,outer,dot))',source)
        self.assertIn('slim recharge indicator',source.lower())

    def test_hud_dock_fits_standard_aspects(self):
        from game.ui.power_dock import POWER_GROUPS,layout_for
        for aspect in (4/3,16/9,21/9):
            for dual in (True,False):
                layout=layout_for(aspect,dual)
                for _cat,_title,kinds in POWER_GROUPS:
                    positions=layout.x_positions(len(kinds))
                    for i,x in enumerate(positions):
                        self.assertLessEqual(abs(x)+layout.frame_half,layout.bar_half-.005)
                        if i:self.assertGreaterEqual(positions[i]-positions[i-1]-2*layout.frame_half,0)
                for z in layout.icon_rows:
                    self.assertGreaterEqual(z-layout.frame_height,layout.bar_bottom)
                    self.assertLessEqual(z+layout.frame_height,layout.tab_z-.037)
                self.assertEqual(len(layout.icon_rows),2 if dual else 1)

    def test_hud_keeps_each_team_and_click_path(self):
        source=(ROOT/'game/ui/interface.py').read_text(encoding='utf-8')
        self.assertIn("teams=((2,) if self.app.network_mode=='client'",source)
        self.assertIn('self.app.activate_power_from_hud(team,kind)',source)
        self.assertIn('self.power_buttons.append((team,kind,icon,bar,outer,dot))',source)
        self.assertIn('self.hud.append(self.power_panel)',source)
        self.assertIn('self.select_power_category(self.power_category)',source)

    def test_health_text_is_short_and_cooldown_below_icons(self):
        source=(ROOT/'game/ui/interface.py').read_text(encoding='utf-8')
        rules=(ROOT/'game/ui/power_dock.py').read_text(encoding='utf-8')
        self.assertIn("self.health_numbers[player].setText(f'جان {hp} / {maximum}')",source)
        self.assertIn("bar['frameSize']=",source)
        self.assertIn("if key == 'grenade':",rules)
        self.assertIn("if key == 'color_bomb':",rules)


if __name__=='__main__':unittest.main()
