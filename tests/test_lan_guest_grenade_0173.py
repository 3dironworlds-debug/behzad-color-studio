"""0.17.8: verify the actual app's host/guest grenade input path without a GPU.

The application depends on Panda3D for its window; these tests load ONLY its
unmodified methods from the source AST, then exercise real Match/LAN code.
This explicitly tests the dispatch guard that the older protocol unit tests
missed. It does not claim a rendered Windows or two-machine result.
"""
from __future__ import annotations

import ast
import socket
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from game.core.state import ArenaSpec, Match
from game.core.grenade import GrenadeSettings
from game.network.lan import LanSession
from game.network.protocol import (apply_snapshot, decode, encode, input_message,
                                   validated_ability_input, validated_grenade_input,
                                   validated_input)

ROOT = Path(__file__).resolve().parents[1]


def actual_game_methods():
    """Compile actual methods, not a duplicate implementation of the guard."""
    tree = ast.parse((ROOT/'game/app.py').read_text(encoding='utf-8'))
    app = next(node for node in tree.body if isinstance(node, ast.ClassDef)
               and node.name == 'BehzadColorTerritory')
    names = {'_network_events', '_throw_grenade', '_color_bomb',
             '_color_bomb_from_peer'}
    methods = [node for node in app.body if isinstance(node, ast.FunctionDef)
               and node.name in names]
    if {node.name for node in methods} != names:
        raise AssertionError('A required game input method has changed')
    cls = ast.ClassDef(name='RealGameMethods', bases=[], keywords=[], body=methods,
                       decorator_list=[], type_params=[])
    ns = {'validated_input': validated_input,
          'validated_ability_input': validated_ability_input,
          'validated_grenade_input': validated_grenade_input}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls],type_ignores=[])),
                 str(ROOT/'game/app.py'), 'exec'), ns)
    return ns['RealGameMethods']


GameMethods = actual_game_methods()


class FakeNet:
    connected = True
    def __init__(self):
        self.received = []
        self._stop = SimpleNamespace(is_set=lambda: False)
    def poll(self):
        events = self.received
        self.received = []
        return events


class GuestGrenadeRegression(unittest.TestCase):
    def make_host(self, net=None):
        host = GameMethods()
        host.network_mode = 'host'
        host.ai = None
        host.match = Match(ArenaSpec(width=12,height=8,spawns=((3,3),(8,3))))
        host.ui = SimpleNamespace(mode='playing')
        host.world = SimpleNamespace(
            capture=lambda event: None,
            environment=SimpleNamespace(cinematic=SimpleNamespace(blast=lambda *a, **k: None)))
        host.grenade_visuals = SimpleNamespace(update=lambda m,dt: None)
        host.particles = None
        host.net = net or FakeNet()
        host.peer_connected = True
        host.remote_input = (0.,0.)
        host._sound = lambda name: None
        return host

    def test_guest_q_reaches_host_and_syncs_to_guest_snapshot(self):
        guest = GameMethods()
        guest.network_mode = 'client'
        guest._remote_grenade = False
        guest._throw_grenade(1)  # Guest uses BLUE Q, but host assigns player 2.
        self.assertTrue(guest._remote_grenade)
        self.assertFalse(hasattr(guest,'match'))  # no local authoritative throw

        host = self.make_host()
        host.net.received = [decode(encode(input_message(0,0,grenade=guest._remote_grenade)))]
        host._network_events()
        self.assertEqual(len(host.match.grenades), 1)
        self.assertEqual(host.match.grenades[0]['owner'], 2)
        self.assertAlmostEqual(host.match.grenade_cooldown[2],host.match.spec.grenade.cooldown)
        self.assertEqual(host.match.grenade_cooldown[1],0)
        replica = Match(host.match.spec)
        apply_snapshot(replica, decode(encode({'type':'snapshot','state':host.match.snapshot()}))['state'])
        self.assertEqual(replica.grenades[0]['owner'],2)
        self.assertEqual(replica.grenade_cooldown[2],host.match.grenade_cooldown[2])

    def test_host_cannot_trigger_guest_with_local_six_key(self):
        host=self.make_host()
        host._throw_grenade(2)  # host's '6' must not impersonate a guest
        host._throw_grenade(2,from_ai=True)  # AI shortcut must not override host
        self.assertEqual(host.match.grenades,[])
        host._throw_grenade(2,from_peer=True)
        self.assertEqual(host.match.grenades[0]['owner'],2)
        host._throw_grenade(2,from_peer=True)
        self.assertEqual(len(host.match.grenades),1)  # existing cooldown

    def test_host_blue_and_local_bot_preserved(self):
        host=self.make_host()
        host._throw_grenade(1)
        self.assertEqual(host.match.grenades[0]['owner'],1)
        local=self.make_host()
        local.network_mode='local'
        local.ai=object()
        local._throw_grenade(2)
        self.assertEqual(local.match.grenades,[])
        local._throw_grenade(2,from_ai=True)
        self.assertEqual(local.match.grenades[0]['owner'],2)
        local._throw_grenade(2,from_peer=True)
        self.assertEqual(len(local.match.grenades),1)

    def test_guest_space_and_q_still_independent(self):
        client=GameMethods()
        client.network_mode='client'
        client._remote_grenade=False
        client._remote_bomb=False
        client._color_bomb(1)
        self.assertTrue(client._remote_bomb)
        self.assertFalse(client._remote_grenade)
        client._throw_grenade(1)
        self.assertTrue(client._remote_bomb and client._remote_grenade)
        host=self.make_host()
        host.net.received=[decode(encode(input_message(0,0,bomb=True,grenade=True)))]
        host._network_events()
        self.assertGreater(host.match.bomb_cooldown[2],0)
        self.assertEqual(host.match.grenades[0]['owner'],2)

    def test_bad_guest_throw_flag_rejected_before_side_effects(self):
        host=self.make_host()
        event=input_message(1,0,bomb=True)
        event['grenade']='yes'  # invalid boolean, cannot execute any action
        host.net.received=[event]
        host._network_events()
        self.assertEqual(host.match.grenades,[])
        self.assertEqual(host.match.bomb_cooldown[2],0)
        self.assertEqual(host.remote_input,(0.,0.))

    def test_paused_finished_and_disabled_matches_reject_guest_grenade(self):
        host=self.make_host()
        host.match.paused=True
        host.net.received=[input_message(0,0,grenade=True)]
        host._network_events()
        self.assertEqual(host.match.grenades,[])
        host.match.paused=False
        host.match.finished=True
        host.net.received=[input_message(0,0,grenade=True)]
        host._network_events()
        self.assertEqual(host.match.grenades,[])
        host.match=Match(ArenaSpec(grenade=GrenadeSettings(enabled=False)))
        host.net.received=[input_message(0,0,grenade=True)]
        host._network_events()
        self.assertEqual(host.match.grenades,[])

    def test_real_loopback_socket_guest_throw_and_host_snapshot(self):
        sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
        sock.close()
        host_net=LanSession('host',port=port,discovery=False).start()
        guest_net=None
        try:
            self.wait_type(host_net,'listening')
            guest_net=LanSession('client',host='127.0.0.1',port=port,discovery=False).start()
            self.wait_type(host_net,'peer_joined')
            self.wait_type(guest_net,'connected')
            host=self.make_host(net=host_net)
            guest_net.send(input_message(0,0,grenade=True))
            deadline=time.monotonic()+4
            while time.monotonic()<deadline and not host.match.grenades:
                host._network_events()
                time.sleep(.015)
            self.assertEqual(len(host.match.grenades),1)
            self.assertEqual(host.match.grenades[0]['owner'],2)
            host_net.send({'type':'snapshot','state':host.match.snapshot()})
            snap=self.wait_type(guest_net,'snapshot')['state']
            guest_match=Match(host.match.spec)
            apply_snapshot(guest_match,snap)
            self.assertEqual(guest_match.grenades[0]['owner'],2)
        finally:
            if guest_net:guest_net.stop()
            host_net.stop()

    @staticmethod
    def wait_type(session,kind):
        deadline=time.monotonic()+4
        while time.monotonic()<deadline:
            for msg in session.poll():
                if msg.get('type')==kind:return msg
                if msg.get('type')=='error':raise AssertionError(msg)
            time.sleep(.012)
        raise AssertionError('Timed out waiting for '+kind)


if __name__=='__main__':unittest.main()
