"""0.17.8: mouse HUD powers, deterministic strikes and LAN-safe data."""
from __future__ import annotations
import json
import math
from pathlib import Path
import unittest
from game.core.state import ArenaSpec, Match
from game.core.powers import ABILITIES,COOLDOWNS
from game.network.protocol import input_message,validated_ability_input,apply_snapshot,encode,decode

ROOT=Path(__file__).resolve().parents[1]

class ClickablePowerTests(unittest.TestCase):
    def setUp(self):
        self.host=Match(ArenaSpec())

    def step(self,match=None,seconds=3.0):
        match=match or self.host
        for _ in range(math.ceil(seconds*60)):
            if match.finished:break
            match.tick(1/60,{})

    def test_three_new_abilities_have_distinct_cooldowns(self):
        self.assertEqual(set(('airstrike','missile','allies','tornado','orbital_laser','dome','reclaim_wave','color_virus','freeze_opponent','emp_storm','teleport_portal','meteor_shower','paint_drones','hologram_decoys','giant_robot'))-set(ABILITIES),set())
        self.assertEqual([COOLDOWNS[p] for p in ('airstrike','missile','allies')],[38,32,35])
        self.assertEqual([COOLDOWNS[p] for p in ('tornado','orbital_laser','dome','reclaim_wave','color_virus','freeze_opponent','emp_storm','teleport_portal','meteor_shower','paint_drones','hologram_decoys','giant_robot')],[41,46,28,24,29,27,34,23,39,31,30,52])

    def test_legacy_map_power_settings_still_have_same_schema(self):
        self.assertEqual(len(ArenaSpec().powers.to_dict()),25)
        self.assertTrue(Match(ArenaSpec()).spec.powers.speed)

    def test_airstrike_is_delayed_and_has_three_3d_jet_events(self):
        result=self.host.use_ability(1,'airstrike')
        self.assertEqual(result,[])
        self.assertEqual(len(self.host.special_events),3)
        self.assertTrue(all(x['kind']=='airstrike' for x in self.host.special_events))
        self.assertTrue(all(x['delay']>1.0 for x in self.host.special_events))
        self.assertIsNone(self.host.use_ability(1,'airstrike'))
        self.step(seconds=2.5)
        self.assertFalse(self.host.special_events)
        self.assertGreater(self.host.score[1],1)

    def test_missile_seeks_reachable_enemy_owned_tiles(self):
        for x,y in ((10,4),(10,5),(11,5),(11,4),(9,5)):
            self.host._claim(x,y,2)
        chosen=self.host._special_target(1)
        self.assertTrue(0<=chosen[0]<14 and 0<=chosen[1]<10)
        self.assertNotIn(chosen,self.host.blocked)
        self.assertEqual(chosen,self.host._special_target(1))
        self.host.use_ability(1,'missile')
        self.assertEqual((self.host.special_events[0]['x'],self.host.special_events[0]['y']),chosen)
        self.step(seconds=1.9)
        self.assertEqual(self.host.owner[chosen[1]][chosen[0]],1)

    def test_guided_missile_hits_after_delay_not_immediately(self):
        enemy=self.host.runners[2]
        self.host._special_target=lambda _:self.host.world_cell(enemy.x,enemy.y)
        before=self.host.health[2]
        self.host.use_ability(1,'missile')
        self.assertEqual(self.host.health[2],before)
        self.step(seconds=1.75)
        self.assertLess(self.host.health[2],before)

    def test_missile_does_not_damage_owner(self):
        hp=self.host.health[1]
        self.host.use_ability(1,'missile')
        self.step(seconds=2)
        self.assertEqual(self.host.health[1],hp)

    def test_shield_reduces_homing_damage(self):
        def trial(shield):
            m=Match(ArenaSpec())
            other=m.runners[2]
            m._special_target=lambda _:m.world_cell(other.x,other.y)
            if shield:m.use_ability(2,'shield')
            m.use_ability(1,'missile')
            self.step(m,seconds=1.8)
            return 100-m.health[2]
        self.assertLess(trial(True),trial(False))

    def test_allies_appear_as_three_clones_and_advance_valid_cells(self):
        self.host.use_ability(1,'allies')
        self.assertGreaterEqual(len(self.host.special_events),2)
        self.assertTrue(all(x['steps']==8 for x in self.host.special_events))
        self.step(seconds=5)
        self.assertFalse(self.host.special_events)
        self.assertGreater(self.host.score[1],1)

    def test_allies_never_walk_through_blocked_cells(self):
        spec=ArenaSpec(blocked=((3,4),(2,5)))
        m=Match(spec)
        self.assertIsNotNone(m.use_ability(1,'allies'))
        self.step(m,seconds=5)
        self.assertTrue(all(m.owner[y][x]==0 for x,y in spec.blocked))

    def test_both_teams_can_use_new_powers(self):
        self.assertIsNotNone(self.host.use_ability(1,'airstrike'))
        self.assertIsNotNone(self.host.use_ability(2,'missile'))
        self.assertEqual(len(self.host.special_events),4)

    def test_no_paused_or_finished_power_activation(self):
        self.host.paused=True
        self.assertIsNone(self.host.use_ability(1,'missile'))
        self.host.paused=False;self.host.finished=True
        self.assertIsNone(self.host.use_ability(1,'allies'))

    def test_host_ability_input_roundtrip(self):
        for power in ('airstrike','missile','allies'):
            wire=decode(encode(input_message(.3,.4,ability=power)))
            self.assertEqual(validated_ability_input(wire),power)
        with self.assertRaises(ValueError):input_message(0,0,ability='py_eval')

    def test_snapshot_transfers_airborne_events(self):
        self.host.use_ability(2,'airstrike')
        guest=Match(ArenaSpec())
        apply_snapshot(guest,json.loads(json.dumps(self.host.snapshot())))
        self.assertEqual(guest.special_events,self.host.special_events)
        self.assertEqual(guest.power_cooldown[2]['airstrike'],38.)

    def test_rejects_malicious_or_broken_special_snapshot(self):
        self.host.use_ability(2,'airstrike')
        template=self.host.snapshot()
        for field,value in [('kind','code'),('owner',3),('x',-1),
                            ('id',True),('steps',999),('delay',float('nan'))]:
            snapshot=json.loads(json.dumps(template))
            snapshot['special_events'][0][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):
                apply_snapshot(Match(ArenaSpec()),snapshot)

    def test_legacy_snapshot_omitting_new_effects_is_supported(self):
        old=self.host.snapshot();old.pop('special_events')
        guest=Match(ArenaSpec())
        apply_snapshot(guest,json.loads(json.dumps(old)))
        self.assertEqual(guest.special_events,[])

    def test_new_events_never_exceed_network_bound(self):
        self.host.use_ability(1,'airstrike')
        self.host.use_ability(2,'airstrike')
        self.host.use_ability(1,'allies')
        self.host.use_ability(2,'allies')
        self.assertLessEqual(len(self.host.special_events),18)

    def test_fourteen_bundled_png_icons_decode(self):
        from PIL import Image
        names=('spray','shield','speed','trap','chain','color_bomb','grenade','airstrike','missile','allies','tornado','orbital_laser','dome','reclaim_wave','color_virus','freeze_opponent','emp_storm','teleport_portal','meteor_shower','paint_drones','hologram_decoys','giant_robot','meteor_shower','paint_drones','hologram_decoys','giant_robot')
        for kind in names:
            path=ROOT/'assets/ui/powers'/f'{kind}.png'
            with self.subTest(kind=kind):
                with Image.open(path) as im:
                    self.assertEqual(im.size,(128,128))
                    self.assertEqual(im.mode,'RGBA')
                    self.assertIsNotNone(im.getbbox())

    def test_game_input_has_no_keyboard_power_bindings(self):
        source=(ROOT/'game/app.py').read_text('utf8')
        self.assertIn('activate_power_from_hud',source)
        self.assertNotIn("self.accept('q',self._throw_grenade",source)
        self.assertNotIn("self.accept('space',self._color_bomb",source)
        self.assertIn("self.accept('f9',self._toggle_frame_recording)",source)

    def test_hud_contains_two_row_icon_layout_and_authoritative_guest_queue(self):
        ui=(ROOT/'game/ui/interface.py').read_text('utf8')
        app=(ROOT/'game/app.py').read_text('utf8')
        self.assertIn('self.power_buttons.append((team,kind,icon,bar,outer,dot))',ui)
        self.assertIn("(2,) if self.app.network_mode=='client'",ui)
        self.assertIn('if player!=2 or len(self._remote_ability_queue)>=5:return',app)
        self.assertIn('self._remote_ability_queue.pop(0)',app)

    def test_visual_uses_existing_rigged_characters_instead_of_replacing_models(self):
        source=(ROOT/'game/effects/special_visual.py').read_text('utf8')
        self.assertIn('try_attach_actor(node,owner)',source)
        self.assertIn('actor.cleanup()',source)
        self.assertIn('jet_tapered_fuselage',source)
        self.assertIn('rocket_nose',source)

    def test_export_contains_power_assets(self):
        from tools.game_export import stage_resources,ExportRequest
        # Copytree of assets is the same packing route used by Windows output.
        src=(ROOT/'tools/game_export.py').read_text('utf8')
        self.assertIn("shutil.copytree(ROOT / 'assets', stage / 'assets')",src)
        self.assertTrue((ROOT/'assets/sounds/power_missile.wav').exists())

class RealAppPowerRouting(unittest.TestCase):
    """Run the real app's dispatch methods without needing the Panda3D window."""
    def test_real_guest_hud_click_reaches_host_with_two_tcp_peers(self):
        import ast,socket,time
        from types import SimpleNamespace
        from game.network.lan import LanSession
        from game.network.protocol import validated_input,validated_ability_input,validated_grenade_input
        tree=ast.parse((ROOT/'game/app.py').read_text('utf8'))
        cl=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='BehzadColorTerritory')
        targets={'activate_power_from_hud','_activate_ability','_network_events'}
        methods=[n for n in cl.body if isinstance(n,ast.FunctionDef) and n.name in targets]
        self.assertEqual({n.name for n in methods},targets)
        module=ast.fix_missing_locations(ast.Module(body=[ast.ClassDef(name='Runtime',bases=[],keywords=[],
            body=methods,decorator_list=[],type_params=[])],type_ignores=[]))
        env={'validated_input':validated_input,'validated_ability_input':validated_ability_input,
             'validated_grenade_input':validated_grenade_input}
        exec(compile(module,'game/app.py','exec'),env)
        runtime=env['Runtime']
        guest=runtime();guest.network_mode='client';guest.match=Match(ArenaSpec())
        guest.world=object();guest.ui=SimpleNamespace(mode='playing')
        guest._remote_ability_queue=[];guest._remote_bomb=False;guest._remote_grenade=False
        guest.activate_power_from_hud(2,'airstrike')
        self.assertEqual(guest._remote_ability_queue,['airstrike'])
        guest.activate_power_from_hud(1,'missile')  # Client cannot impersonate host.
        self.assertEqual(guest._remote_ability_queue,['airstrike'])
        s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close()
        server=LanSession('host',port=port,discovery=False).start();client=None
        try:
            def wait(net,kind):
                deadline=time.monotonic()+4
                while time.monotonic()<deadline:
                    for item in net.poll():
                        if item.get('type')==kind:return item
                        if item.get('type')=='error':raise AssertionError(item)
                    time.sleep(.012)
                raise AssertionError('LAN '+kind+' timeout')
            wait(server,'listening')
            client=LanSession('client',host='127.0.0.1',port=port,discovery=False).start()
            wait(server,'peer_joined');wait(client,'connected')
            host=runtime();host.network_mode='host';host.ai=None;host.match=Match(ArenaSpec())
            host.ui=SimpleNamespace(mode='playing',update_hud=lambda m:None)
            host.world=SimpleNamespace(capture=lambda e:None)
            host.net=server;host.peer_connected=True;host.remote_input=(0.,0.)
            host.runners={};host.particles=None;host._sound=lambda name:None
            client.send(input_message(0,0,ability=guest._remote_ability_queue.pop(0)))
            deadline=time.monotonic()+4
            while time.monotonic()<deadline and not host.match.special_events:
                host._network_events()
                time.sleep(.014)
            self.assertEqual(len(host.match.special_events),3)
            self.assertEqual({e['owner'] for e in host.match.special_events},{2})
            server.send({'type':'snapshot','state':host.match.snapshot()})
            packet=wait(client,'snapshot')
            replica=Match(ArenaSpec());apply_snapshot(replica,packet['state'])
            self.assertEqual(len(replica.special_events),3)
        finally:
            if client:client.stop()
            server.stop()

if __name__=='__main__':unittest.main()
