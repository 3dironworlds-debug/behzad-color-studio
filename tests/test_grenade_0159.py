"""0.15.9 regression tests: timed visible paint charges, HP, LAN and editor."""
import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from game.core.grenade import GrenadeSettings,damage_at
from game.core.state import Match,ArenaSpec
from game.network.protocol import (input_message,validated_input,validated_grenade_input,
                                   encode,decode,apply_snapshot,level_data)
from editor.model import LevelDocument

ROOT=Path(__file__).resolve().parents[1]

class TimedGrenadeTests(unittest.TestCase):
    def match(self, **cfg):
        return Match(ArenaSpec(width=12,height=8,spawns=((3,3),(8,3)),
                grenade=GrenadeSettings(**cfg)))

    def tick(self, match, ticks=20):
        for _ in range(ticks):match.tick(.1,{})

    def test_spawned_bomb_is_not_instant_damage_or_capture(self):
        m=self.match();old=[row[:] for row in m.owner]
        bomb=m.throw_grenade(1)
        self.assertIsNotNone(bomb)
        self.assertEqual(bomb['remaining'],2.)
        self.assertEqual(len(m.grenades),1)
        self.assertEqual(m.health,{1:100,2:100})
        self.assertEqual(m.owner,old)
        self.assertEqual(m.grenade_cooldown[1],9.)

    def test_two_second_fuse_and_explosion(self):
        m=self.match();m.throw_grenade(1)
        self.tick(m,19)
        self.assertEqual(len(m.grenades),1)
        self.assertFalse(any(e['type']=='explode' for e in m.grenade_events))
        m.tick(.1,{})
        self.assertEqual(len(m.grenades),0)
        self.assertEqual(m.grenade_events[-1]['type'],'explode')
        self.assertGreater(m.score[1],1)

    def test_radius_reduces_damage_and_outside_zero(self):
        radius=3.0
        self.assertEqual(damage_at(0,radius,80),80)
        self.assertGreater(damage_at(.5,radius,80),damage_at(2.5,radius,80))
        self.assertEqual(damage_at(3.1,radius,80),0)

    def test_blast_damages_opponent_but_not_owner(self):
        m=self.match()
        bomb=m.throw_grenade(1)
        m.runners[2].x,m.runners[2].y=bomb['x'],bomb['y']
        self.tick(m)
        self.assertEqual(m.health[1],100)
        self.assertEqual(m.health[2],20)
        self.assertEqual(m.grenade_events[-1]['damages'],{2:80})

    def test_two_center_hits_end_game_at_zero_health(self):
        m=self.match()
        for attack in range(2):
            m.grenade_cooldown[1]=0
            bomb=m.throw_grenade(1)
            m.runners[2].x,m.runners[2].y=bomb['x'],bomb['y']
            self.tick(m)
        self.assertTrue(m.finished)
        self.assertEqual(m.health[2],0)
        self.assertEqual(m.winner,1)
        self.assertEqual(m.finish_reason,'health')
        self.assertEqual(m.tick(.1,{}),[])
        self.assertIsNone(m.throw_grenade(1))

    def test_reverse_winner_works_and_ignores_other_victory_modes(self):
        m=self.match()
        m.grenade_cooldown[2]=0
        bomb=m.throw_grenade(2)
        m.runners[1].x,m.runners[1].y=bomb['x'],bomb['y']
        m.health[1]=5
        self.tick(m)
        self.assertEqual(m.winner,2)
        self.assertEqual(m.finish_reason,'health')

    def test_shield_halves_damage(self):
        m=self.match();m.shield_left[2]=3.
        bomb=m.throw_grenade(1)
        m.runners[2].x,m.runners[2].y=bomb['x'],bomb['y']
        self.tick(m)
        self.assertEqual(m.health[2],60)

    def test_friendly_fire_optional(self):
        m=self.match(friendly_fire=True)
        bomb=m.throw_grenade(1)
        m.runners[1].x,m.runners[1].y=bomb['x'],bomb['y']
        self.tick(m)
        self.assertLess(m.health[1],100)

    def test_blocked_target_falls_back_to_walkable_cell(self):
        spec=ArenaSpec(width=10,height=8,spawns=((3,3),(8,4)),blocked=((3,5),(3,6),(3,7)))
        m=Match(spec)
        bomb=m.throw_grenade(1)
        self.assertNotIn(m.world_cell(bomb['x'],bomb['y']),m.blocked)

    def test_cooldown_pause_and_disabled(self):
        m=self.match();m.paused=True
        self.assertIsNone(m.throw_grenade(1))
        m.paused=False;m.throw_grenade(1)
        self.assertIsNone(m.throw_grenade(1))
        m.paused=True;old=m.grenades[0]['remaining']
        self.tick(m)
        self.assertAlmostEqual(m.grenades[0]['remaining'],old)
        n=self.match(enabled=False)
        self.assertIsNone(n.throw_grenade(1))

    def test_health_and_cooldown_are_in_snapshots(self):
        m=self.match();m.health[1]=57;m.throw_grenade(2)
        snap=m.snapshot()
        self.assertEqual(snap['health'][1],57)
        self.assertEqual(len(snap['grenades']),1)
        self.assertAlmostEqual(snap['grenade_cooldown'][2],9.)

    def test_settings_are_validated(self):
        for values in ({'fuse':0},{'fuse':float('nan')},{'damage':0},
                       {'max_health':True},{'radius_tiles':12},{'enabled':1},
                       {'surprise_setting':5}):
            with self.subTest(values=values):
                with self.assertRaises(ValueError):GrenadeSettings.from_dict(values)
        self.assertEqual(GrenadeSettings.from_dict().to_dict()['fuse'],2.)

    def test_old_map_without_grenade_defaults_safely(self):
        raw=json.loads((ROOT/'levels'/'island01.json').read_text(encoding='utf-8'))
        raw.pop('grenade',None)
        spec=ArenaSpec.from_dict(raw)
        self.assertTrue(spec.grenade.enabled)
        self.assertEqual(spec.grenade.max_health,100)

    def test_editor_roundtrip_and_undo(self):
        doc=LevelDocument.blank()
        config=GrenadeSettings(damage=45,fuse=3.,radius_tiles=2.5).to_dict()
        self.assertTrue(doc.update_properties(grenade=config))
        self.assertEqual(ArenaSpec.from_dict(doc.data).grenade.damage,45)
        with TemporaryDirectory() as folder:
            path=doc.save(Path(folder)/'demo.json')
            reloaded=LevelDocument.load(path)
            self.assertEqual(reloaded.data['grenade'],config)
        self.assertTrue(doc.undo())
        self.assertEqual(ArenaSpec.from_dict(doc.data).grenade.damage,80)

    def test_lan_roundtrip_host_authoritative(self):
        host=self.match();guest=self.match()
        host.health[1]=40
        bomb=host.throw_grenade(2)
        payload=json.loads(encode({'type':'snapshot','state':host.snapshot()}))
        apply_snapshot(guest,payload['state'])
        self.assertEqual(guest.health,{1:40,2:100})
        self.assertEqual(guest.grenades[0]['id'],bomb['id'])
        self.assertEqual(guest.grenades[0]['owner'],2)

    def test_lan_rejects_forged_health_timer_and_bomb(self):
        host=self.match();host.throw_grenade(1)
        for mutation in ('health','cool','id','coords','fuse'):
            snap=host.snapshot()
            if mutation=='health':snap['health'][1]=-1
            if mutation=='cool':snap['grenade_cooldown'][1]=999
            if mutation=='id':snap['grenades'][0]['id']=-10
            if mutation=='coords':snap['grenades'][0]['x']=float('nan')
            if mutation=='fuse':snap['grenades'][0]['remaining']=9.0
            with self.subTest(mutation=mutation):
                with self.assertRaises(ValueError):apply_snapshot(self.match(),json.loads(json.dumps(snap)))

    def test_lan_input_one_shot_preserves_legacy_keys(self):
        message=input_message(1,0,grenade=True)
        self.assertEqual(validated_input(message),(1.,0.,False))
        self.assertTrue(validated_grenade_input(message))
        self.assertTrue(validated_grenade_input(decode(encode(message))))
        self.assertFalse(validated_grenade_input(input_message(0,0)))
        with self.assertRaises(ValueError):validated_grenade_input({'grenade':'true'})

    def test_all_level_data_transport_contains_settings(self):
        spec=ArenaSpec.from_dict(json.loads((ROOT/'levels'/'grenade_showcase.json').read_text(encoding='utf-8')))
        wire=level_data(spec)
        self.assertEqual(wire['grenade']['fuse'],2.)
        self.assertEqual(ArenaSpec.from_dict(wire).grenade.max_health,100)

    def test_assets_present_and_runtime_uses_visible_bomb(self):
        for path in ('game/effects/grenade_visual.py','assets/textures/bomb_flame.png',
                     'assets/sounds/grenade_blast.wav','assets/sounds/grenade_throw.wav'):
            self.assertTrue((ROOT/path).is_file(),path)
        source=(ROOT/'game/app.py').read_text(encoding='utf-8')
        self.assertIn('GrenadeVisuals',source)
        self.assertIn("def activate_power_from_hud(self,player,ability):",source)
        self.assertNotIn("self.accept('q',self._throw_grenade,[1])",source)
        self.assertIn('self.grenade_visuals.update(self.match,dt)',source)
        self.assertIn('grenade_detonation',source)

if __name__=='__main__':unittest.main()
