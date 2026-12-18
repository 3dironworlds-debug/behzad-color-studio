"""0.17.8: four new powers, HUD assets and LAN timers."""
from __future__ import annotations
import unittest, json
from pathlib import Path
from game.core.state import ArenaSpec, Match
from game.core.powers import ABILITIES, COOLDOWNS
from game.network.protocol import apply_snapshot

ROOT=Path(__file__).resolve().parents[1]

class Stage0178PowerTests(unittest.TestCase):
    def test_new_abilities_registered(self):
        for name in ('color_virus','freeze_opponent','emp_storm','teleport_portal'):
            self.assertIn(name,ABILITIES)
            self.assertGreater(COOLDOWNS[name],0)

    def test_icons_exist(self):
        folder=ROOT/'assets'/'ui'/'powers'
        for name in ('color_virus','freeze_opponent','emp_storm','teleport_portal'):
            self.assertTrue((folder/(name+'.png')).is_file())

    def test_color_virus_spreads_over_time(self):
        spec=ArenaSpec.from_dict({'width':10,'height':8,'spawns':[(1,1),(8,6)]})
        m=Match(spec)
        target=m._special_target(1)
        self.assertIsNotNone(target)
        m.use_ability(1,'color_virus')
        for _ in range(40): m.tick(.08,{})
        owned=sum(1 for row in m.owner for owner in row if owner==1)
        self.assertGreaterEqual(owned,6)

    def test_freeze_and_emp_apply_status_timers(self):
        spec=ArenaSpec.from_dict({'width':10,'height':8,'spawns':[(1,1),(8,6)]})
        m=Match(spec)
        cell=m.world_cell(m.runners[2].x,m.runners[2].y)
        m.runners[1].x,m.runners[1].y=m.cell_center(*cell)
        m.use_ability(1,'freeze_opponent')
        for _ in range(10): m.tick(.1,{})
        self.assertGreater(m.frozen_left[2],0)
        m.use_ability(1,'emp_storm')
        for _ in range(14): m.tick(.1,{})
        self.assertGreater(m.emp_left[2],0)

    def test_teleport_moves_runner(self):
        spec=ArenaSpec.from_dict({'width':10,'height':8,'spawns':[(1,1),(8,6)]})
        m=Match(spec)
        before=(m.runners[1].x,m.runners[1].y)
        m.use_ability(1,'teleport_portal')
        after=(m.runners[1].x,m.runners[1].y)
        self.assertNotEqual(before,after)

    def test_snapshot_accepts_new_timers(self):
        spec=ArenaSpec.from_dict({'width':10,'height':8,'spawns':[(1,1),(8,6)]})
        host=Match(spec)
        host.frozen_left[2]=2.5; host.emp_left[1]=3.5
        snap=json.loads(json.dumps(host.snapshot()))
        guest=Match(spec)
        apply_snapshot(guest,snap,apply_players=True)
        self.assertAlmostEqual(guest.frozen_left[2],2.5,places=2)
        self.assertAlmostEqual(guest.emp_left[1],3.5,places=2)

if __name__=='__main__':
    unittest.main()
