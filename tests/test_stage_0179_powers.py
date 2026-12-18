"""0.17.10: four additional powers and assets."""
from __future__ import annotations
import unittest, json
from pathlib import Path
from game.core.state import ArenaSpec, Match
from game.core.powers import ABILITIES, COOLDOWNS
from game.network.protocol import apply_snapshot

ROOT=Path(__file__).resolve().parents[1]

class Stage0179PowersTests(unittest.TestCase):
    def test_registered(self):
        for name in ('meteor_shower','paint_drones','hologram_decoys','giant_robot'):
            self.assertIn(name,ABILITIES)
            self.assertGreater(COOLDOWNS[name],0)

    def test_icons_and_sounds_exist(self):
        for name in ('meteor_shower','paint_drones','hologram_decoys','giant_robot'):
            self.assertTrue((ROOT/'assets'/'ui'/'powers'/f'{name}.png').is_file())
            self.assertTrue((ROOT/'assets'/'sounds'/f'power_{name}.wav').is_file())

    def make_match(self):
        spec=ArenaSpec.from_dict({'width':11,'height':9,'spawns':[(1,1),(9,7)]})
        return Match(spec)

    def test_meteor_shower_creates_impacts(self):
        m=self.make_match()
        m.use_ability(1,'meteor_shower')
        impacts=0
        for _ in range(60):
            m.tick(.1,{})
            impacts += sum(1 for ev in m.special_impacts if ev['kind']=='meteor_shower')
        self.assertGreaterEqual(impacts,3)

    def test_paint_drones_claims_tiles(self):
        m=self.make_match()
        before=sum(1 for row in m.owner for own in row if own==1)
        m.use_ability(1,'paint_drones')
        for _ in range(50):m.tick(.1,{})
        after=sum(1 for row in m.owner for own in row if own==1)
        self.assertGreater(after,before)

    def test_hologram_and_robot_effects(self):
        m=self.make_match()
        m.use_ability(1,'hologram_decoys')
        self.assertTrue(any(ev['kind']=='hologram_decoys' for ev in m.special_events))
        for _ in range(20):m.tick(.1,{})
        m2=self.make_match()
        m2.use_ability(1,'giant_robot')
        self.assertTrue(any(ev['kind']=='giant_robot' for ev in m2.special_events))
        for _ in range(30):m2.tick(.1,{})

    def test_snapshot_roundtrip(self):
        host=self.make_match()
        host.use_ability(1,'paint_drones')
        snap=json.loads(json.dumps(host.snapshot()))
        guest=self.make_match()
        apply_snapshot(guest,snap,apply_players=True)
        self.assertEqual(len(guest.special_events),len(host.special_events))

if __name__=='__main__':
    unittest.main()
