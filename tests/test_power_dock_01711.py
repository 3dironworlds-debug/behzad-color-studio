"""Regression coverage for the 0.17.11 categorized mouse power dock."""
from __future__ import annotations
from hashlib import sha256
from math import ceil
from pathlib import Path
from unittest import TestCase
from game.core.state import ArenaSpec,Match
from game.ui.power_dock import (POWER_GROUPS,POWER_KINDS,POWER_LOOKUP,
    POWER_DESCRIPTIONS,layout_for,power_info,power_ready,status_text)

ROOT=Path(__file__).resolve().parents[1]


class PowerDockLogicTests(TestCase):
    def test_exactly_22_unique_powers_with_seven_max_per_page(self):
        self.assertEqual(len(POWER_GROUPS),4)
        self.assertEqual(len(POWER_KINDS),22)
        self.assertEqual(len(set(POWER_KINDS)),22)
        self.assertLessEqual(max(len(group) for _,_,group in POWER_GROUPS),7)
        self.assertEqual(len(POWER_DESCRIPTIONS),22)
        self.assertTrue(all(POWER_LOOKUP[name] in ('core','air','territory','tactics') for name in POWER_KINDS))

    def test_layout_nonoverlap_across_aspects_and_player_modes(self):
        for aspect in (1.0,4/3,16/9,21/9,32/9):
            for dual in (False,True):
                with self.subTest(aspect=aspect,dual=dual):
                    dock=layout_for(aspect,dual)
                    self.assertEqual(len(dock.icon_rows),2 if dual else 1)
                    self.assertLess(dock.bar_bottom,dock.bar_top)
                    self.assertEqual(dock.icon_half,dock.icon_height)  # no icon distortion
                    for _category,_title,kinds in POWER_GROUPS:
                        positions=dock.x_positions(len(kinds))
                        self.assertEqual(len(positions),len(kinds))
                        for ix,x in enumerate(positions):
                            self.assertLessEqual(abs(x)+dock.frame_half,dock.bar_half-.025)
                            if ix:
                                self.assertGreaterEqual(x-positions[ix-1]-dock.frame_half*2,0.)
                    for z in dock.icon_rows:
                        self.assertGreaterEqual(z-dock.frame_height,dock.bar_bottom)
                        self.assertLessEqual(z+dock.frame_height,dock.tab_z-.038)
                    if dual:
                        self.assertGreater(dock.icon_rows[0]-dock.frame_height,
                                           dock.icon_rows[1]+dock.frame_height)

    def test_clicks_gated_but_available_powers_remain_usable(self):
        match=Match(ArenaSpec())
        for owner in (1,2):
            for power in POWER_KINDS:
                enabled,cd=power_info(match,owner,power)
                self.assertTrue(enabled)
                self.assertEqual(cd,0.0)
                self.assertTrue(power_ready(match,owner,power))
                self.assertIn('آماده',status_text(match,owner,power))
        match.use_ability(1,'speed')
        enabled,cd=power_info(match,1,'speed')
        self.assertTrue(enabled)
        self.assertGreater(cd,0)
        self.assertFalse(power_ready(match,1,'speed'))
        self.assertIn(str(ceil(cd)),status_text(match,1,'speed'))
        match.paused=True
        self.assertFalse(power_ready(match,2,'speed'))
        match.paused=False
        match.frozen_left[2]=1.0
        self.assertFalse(power_ready(match,2,'grenade'))
        match.frozen_left[2]=0.0
        match.emp_left[2]=2.0
        self.assertFalse(power_ready(match,2,'meteor_shower'))

    def test_disabled_powers_never_show_ready(self):
        spec=ArenaSpec.from_dict({'powers':{'dome':False}})
        match=Match(spec)
        self.assertEqual(power_info(match,1,'dome'),(False,0.0))
        self.assertFalse(power_ready(match,1,'dome'))
        self.assertEqual(status_text(match,1,'dome'),'غیرفعال')

    def test_tooltip_and_ability_routing_remains_mouse_only(self):
        ui=(ROOT/'game/ui/interface.py').read_text('utf8')
        self.assertIn('def select_power_category',ui)
        self.assertIn('def _show_power_tooltip',ui)
        self.assertIn('def _click_power',ui)
        self.assertIn('self.app.activate_power_from_hud(team,kind)',ui)
        self.assertIn('self.power_tooltip_panel.hide()',ui)
        self.assertIn('self.power_buttons.append((team,kind,icon,bar,outer,dot))',ui)
        self.assertIn('self.power_dock_layout.frame_half',ui)
        self.assertIn('if POWER_LOOKUP[kind]!=self.power_category:continue',ui)
        self.assertNotIn('self.cooldowns=ChangeablePersianCaption',ui)
        self.assertNotIn('self.power_status=ChangeablePersianCaption',ui)

    def test_new_dock_background_is_rgba_and_readable(self):
        from PIL import Image
        img=ROOT/'assets/ui/hud/power_dock_panel.png'
        self.assertTrue(img.is_file())
        with Image.open(img) as im:
            self.assertEqual(im.mode,'RGBA')
            self.assertGreaterEqual(im.size[0],1400)
            self.assertGreaterEqual(im.size[1],300)

if __name__=='__main__':
    import unittest; unittest.main()
