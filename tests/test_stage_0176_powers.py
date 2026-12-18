"""0.17.8 regression tests for four new clickable powers."""
from __future__ import annotations
import json
import math
import unittest
from game.core.state import ArenaSpec, Match
from game.network.protocol import apply_snapshot

class Stage0177PowerTests(unittest.TestCase):
    def make(self, **kw):
        return Match(ArenaSpec(width=12,height=8,spawns=((2,3),(9,4)),**kw))

    def step(self, match, seconds=3.0):
        for _ in range(math.ceil(seconds*60)):
            if match.finished:
                break
            match.tick(1/60,{})

    def test_tornado_advances_and_slows_enemy(self):
        m=self.make()
        enemy=m.runners[2]
        enemy.x,enemy.y=m.cell_center(4,3)
        start=m.world_cell(m.runners[1].x,m.runners[1].y)
        result=m.use_ability(1,'tornado')
        self.assertEqual(result,[])
        self.assertEqual(len(m.special_events),1)
        self.assertEqual(m.special_events[0]['kind'],'tornado')
        self.step(m,seconds=.45)
        moved=(m.special_events[0]['x'],m.special_events[0]['y'])
        self.assertNotEqual(moved,start)
        self.step(m,seconds=1.2)
        self.assertGreater(m.slow_left[2],0)
        self.assertGreater(m.score[1],1)

    def test_orbital_laser_strikes_after_delay(self):
        m=self.make()
        other=m.runners[2]
        chosen=m.world_cell(other.x,other.y)
        m._special_target=lambda _:chosen
        before=m.health[2]
        m.use_ability(1,'orbital_laser')
        self.assertEqual(m.health[2],before)
        self.step(m,seconds=1.9)
        self.assertLess(m.health[2],before)
        self.assertEqual(m.owner[chosen[1]][chosen[0]],1)

    def test_dome_prevents_enemy_reclaim_near_center(self):
        m=self.make()
        center=m.world_cell(m.runners[1].x,m.runners[1].y)
        m.use_ability(1,'dome')
        m._claim(center[0],center[1],2)
        self.assertEqual(m.owner[center[1]][center[0]],1)
        self.step(m,seconds=6.1)
        m._claim(center[0],center[1],2)
        self.assertEqual(m.owner[center[1]][center[0]],2)

    def test_reclaim_wave_expands_outward(self):
        m=self.make()
        center=m.world_cell(m.runners[1].x,m.runners[1].y)
        far=(center[0]+2, center[1])
        self.assertEqual(m.owner[far[1]][far[0]],0)
        m.use_ability(1,'reclaim_wave')
        self.step(m,seconds=.3)
        self.assertTrue(m.special_events)
        self.step(m,seconds=1.0)
        self.assertEqual(m.owner[far[1]][far[0]],1)

    def test_snapshot_roundtrip_new_special_events(self):
        m=self.make()
        m.use_ability(1,'dome')
        m.use_ability(2,'tornado')
        guest=self.make()
        apply_snapshot(guest,json.loads(json.dumps(m.snapshot())))
        self.assertEqual(guest.special_events,m.special_events)
        self.assertEqual(guest.power_cooldown[1]['dome'],m.power_cooldown[1]['dome'])
        self.assertEqual(guest.power_cooldown[2]['tornado'],m.power_cooldown[2]['tornado'])

if __name__=='__main__':
    unittest.main()
