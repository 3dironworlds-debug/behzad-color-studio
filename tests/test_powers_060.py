"""Version 0.6 powers, scoring, editor, authoritative LAN regression tests."""
import json
from pathlib import Path
import tempfile
import unittest
from game.core.state import ArenaSpec,Match
from game.core.powers import PowerSettings,ABILITIES,COOLDOWNS
from game.network.protocol import (input_message,validated_input,validated_ability_input,
                                   apply_snapshot,encode,decode,level_data)
from editor.model import LevelDocument

class PowerTests(unittest.TestCase):
    def make(self,**kw):
        return Match(ArenaSpec(width=12,height=8,spawns=((2,3),(9,4)),**kw))

    def test_default_legacy_maps_stay_readable(self):
        old=ArenaSpec.from_dict({'width':12,'height':8,'spawns':[[2,3],[9,4]]})
        self.assertFalse(old.bonus_cells)
        self.assertEqual(len(old.powers.to_dict()),25)

    def test_invalid_power_values_fail_before_play(self):
        for setting in ({'speed_multiplier':100},{'shield':1},{'trap_duration':-2},
                        {'spray_range':.4},{'chain_radius':9},{'wrong':True}):
            with self.subTest(setting=setting):
                with self.assertRaises(ValueError):PowerSettings.from_dict(setting)

    def test_spray_captures_straight_line_and_stops_at_wall(self):
        m=self.make(blocked=((2,5),))
        m.runners[1].heading=0  # Forward is +Y.
        events=m.use_ability(1,'spray')
        self.assertEqual([e.y for e in events],[4])
        self.assertEqual(m.owner[5][2],0)
        self.assertGreater(m.power_cooldown[1]['spray'],0)

    def test_spray_cooldown_prevents_spamming(self):
        m=self.make()
        self.assertIsNotNone(m.use_ability(1,'spray'))
        self.assertIsNone(m.use_ability(1,'spray'))
        for i in range(60):m.tick(.1)
        self.assertIsNotNone(m.use_ability(1,'spray'))

    def test_shield_prevents_territory_theft_near_actor(self):
        m=self.make()
        x,y=3,3
        m._claim(x,y,1)
        m.use_ability(1,'shield')
        m._claim(x,y,2)
        self.assertEqual(m.owner[y][x],1)
        for i in range(51):m.tick(.1)
        m._claim(x,y,2)
        self.assertEqual(m.owner[y][x],2)

    def test_speed_raises_velocity_then_reverts(self):
        base=self.make()
        fast=self.make()
        fast.use_ability(1,'speed')
        base.tick(.1,{1:(1,0)})
        fast.tick(.1,{1:(1,0)})
        self.assertGreater(fast.runners[1].x,base.runners[1].x)
        for i in range(50):fast.tick(.1)
        self.assertEqual(fast.speed_left[1],0)

    def test_trap_slows_opponent_and_expires(self):
        m=self.make()
        m.use_ability(1,'trap')
        self.assertEqual(len(m.traps),1)
        enemy=m.runners[2]
        enemy.x,enemy.y=m.cell_center(3,3)
        for i in range(5):m.tick(.1,{2:(-1,0)})
        self.assertEqual(len(m.traps),0)
        self.assertGreater(m.slow_left[2],0)
        for i in range(31):m.tick(.1)
        self.assertEqual(m.slow_left[2],0)

    def test_trap_is_maximum_three_per_player(self):
        m=self.make()
        for index in range(4):
            m.power_cooldown[1]['trap']=0
            m.runners[1].x,m.runners[1].y=m.cell_center(index+1,2)
            m.use_ability(1,'trap')
        self.assertLessEqual(len(m.traps),3)

    def test_chain_spreads_without_crossing_walls(self):
        m=self.make(blocked=((3,3),(3,4),(3,2)))
        m.use_ability(1,'chain')
        self.assertEqual(m.owner[3][3],0)
        self.assertEqual(m.owner[3][4],0)
        self.assertEqual(m.owner[3][1],1)

    def test_disabled_and_paused_powers_do_not_activate(self):
        m=self.make(powers=PowerSettings(trap=False))
        self.assertIsNone(m.use_ability(1,'trap'))
        m.paused=True
        self.assertIsNone(m.use_ability(1,'shield'))
        m.paused=False;m.finished=True
        self.assertIsNone(m.use_ability(1,'speed'))
        with self.assertRaises(ValueError):m.use_ability(1,'hack')
        with self.assertRaises(ValueError):m.use_ability(3,'spray')

    def test_bonus_cell_uses_weighted_scores_and_reclaim(self):
        m=self.make(bonus_cells=((4,4),))
        m._claim(4,4,1)
        self.assertEqual(m.score[1],3)
        m._claim(4,4,2)
        self.assertEqual(m.score[1],1)
        self.assertEqual(m.score[2],3)

    def test_host_snapshot_preserves_all_effects_and_scoring(self):
        spec=ArenaSpec(width=12,height=8,spawns=((2,3),(9,4)),bonus_cells=((2,4),))
        host=Match(spec)
        host.use_ability(1,'shield')
        host.use_ability(2,'speed')
        host.use_ability(1,'trap')
        host._claim(2,4,1)
        snapshot=decode(encode({'type':'snapshot','state':host.snapshot()}).strip())['state']
        peer=Match(ArenaSpec.from_dict(level_data(spec)))
        apply_snapshot(peer,snapshot)
        self.assertEqual(peer.score,host.score)
        self.assertEqual(peer.traps,host.traps)
        self.assertEqual(peer.shield_left,host.shield_left)
        self.assertEqual(peer.speed_left,host.speed_left)
        self.assertEqual(peer.power_cooldown,host.power_cooldown)

    def test_lan_rejects_invalid_power_message_and_timers(self):
        for name in ('bad','eval()','',1):
            with self.assertRaises(ValueError):validated_ability_input({'ability':name})
        self.assertEqual(validated_input(input_message(1,0,True,'chain')),(1.,0.,True))
        self.assertEqual(validated_ability_input(input_message(1,0,True,'chain')),'chain')
        peer=self.make();snap=peer.snapshot()
        snap['power_cooldown'][1]['spray']=float('nan')
        with self.assertRaises(ValueError):apply_snapshot(peer,snap)

    def test_editor_bonus_paints_persists_and_undo_redo(self):
        doc=LevelDocument.blank()
        self.assertTrue(doc.paint(3,3,'bonus'))
        self.assertIn([3,3],doc.data['bonus_cells'])
        self.assertTrue(doc.undo())
        self.assertNotIn([3,3],doc.data['bonus_cells'])
        self.assertTrue(doc.redo())
        with tempfile.TemporaryDirectory() as temp:
            loaded=LevelDocument.load(doc.save(Path(temp)/'custom.json'))
            self.assertEqual(loaded.data['bonus_cells'],[[3,3]])
            self.assertIn((3,3),ArenaSpec.from_dict(loaded.data).bonus_cells)

    def test_editor_power_settings_roundtrip(self):
        doc=LevelDocument.blank()
        modified=PowerSettings(shield=False,speed_multiplier=2.1)
        doc.update_properties(powers=modified.to_dict())
        with tempfile.TemporaryDirectory() as temp:
            loaded=LevelDocument.load(doc.save(Path(temp)/'power.json'))
            self.assertFalse(ArenaSpec.from_dict(loaded.data).powers.shield)
            self.assertAlmostEqual(loaded.data['powers']['speed_multiplier'],2.1)

    def test_five_effect_sounds_exist_and_are_pcm(self):
        import wave
        root=Path(__file__).resolve().parents[1]
        for key in ABILITIES:
            with wave.open(str(root/'assets'/'sounds'/('power_'+key+'.wav')),'rb') as audio:
                self.assertEqual(audio.getnchannels(),1)
                self.assertGreater(audio.getnframes(),3000)

if __name__=='__main__':unittest.main()
