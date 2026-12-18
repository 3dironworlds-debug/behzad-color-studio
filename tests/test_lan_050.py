import socket, time, unittest
from game.network.protocol import (encode,decode,input_message,validated_input,
                                   apply_snapshot,level_data,MAX_FRAME,SmoothPlayers)
from game.network.lan import LanSession
from game.core.state import Match,ArenaSpec


def wait_event(session,name,timeout=3):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        for message in session.poll():
            if message.get('type')==name:return message
            if message.get('type')=='error':raise AssertionError(message)
        time.sleep(.015)
    raise AssertionError('Timed out waiting for '+name)

class LanTests(unittest.TestCase):
    def test_input_rejects_invalid_data(self):
        for invalid in ({'type':'input','dx':1e308,'dy':1},
                        {'type':'input','dx':2,'dy':1},
                        {'type':'input','dx':'1','dy':0}):
            with self.assertRaises(ValueError):validated_input(invalid)
        self.assertEqual(validated_input(input_message(1,-1,True)),(1.,-1.,True))

    def test_frames_are_bounded(self):
        m=input_message(0,1)
        self.assertEqual(decode(encode(m).strip()),m)
        with self.assertRaises(ValueError):encode({'type':'big','x':'x'*MAX_FRAME})

    def test_map_and_authoritative_snapshot(self):
        match=Match(ArenaSpec());match.tick(.016,{1:(1,0)})
        copy=Match(ArenaSpec.from_dict(level_data(match.spec)))
        snapshot=match.snapshot()
        positions=apply_snapshot(copy,{**snapshot,'scores':{str(k):v for k,v in snapshot['scores'].items()},
                                        'players':{str(k):v for k,v in snapshot['players'].items()},
                                        'bomb_cooldown':{str(k):v for k,v in snapshot['bomb_cooldown'].items()}},apply_players=False)
        self.assertEqual(copy.score,match.score)
        self.assertIn(1,positions)
        smoother=SmoothPlayers();smoother.ingest(positions);smoother.update(copy,.1)
        self.assertLess(abs(copy.runners[1].x-positions[1][0]),1)

    def test_reject_corrupted_terrain(self):
        m=Match(ArenaSpec());snap=m.snapshot();snap['owners'][0][0]=19
        with self.assertRaises(ValueError):apply_snapshot(m,snap)

    def test_loopback_two_peer_handshake_commands_and_snapshot(self):
        temp=socket.socket();temp.bind(('127.0.0.1',0));port=temp.getsockname()[1];temp.close()
        host=LanSession('host',port=port,discovery=False).start()
        guest=None
        try:
            wait_event(host,'listening')
            guest=LanSession('client',host='127.0.0.1',port=port,discovery=False).start()
            wait_event(host,'peer_joined')
            wait_event(guest,'connected')
            self.assertTrue(host.connected and guest.connected)
            guest.send(input_message(1,0,True))
            got=wait_event(host,'input')
            self.assertEqual(validated_input(got),(1.,0.,True))
            spec=ArenaSpec()
            host.send({'type':'start','level':level_data(spec)})
            started=wait_event(guest,'start')
            self.assertEqual(started['level']['width'],spec.width)
            match=Match(spec)
            host.send({'type':'snapshot','state':match.snapshot()})
            state=wait_event(guest,'snapshot')['state']
            self.assertEqual(state['scores']['1'],1)
            # Exercise active color capture, bomb events, time and owner sync.
            host_match=Match(spec)
            host_match.tick(.016,{1:(1.,0.),2:(-1.,0.)})
            host_match.use_color_bomb(2)
            host.send({'type':'snapshot','state':host_match.snapshot()})
            state2=wait_event(guest,'snapshot')['state']
            client_match=Match(spec)
            target=apply_snapshot(client_match,state2)
            self.assertEqual(client_match.score,host_match.score)
            self.assertEqual(client_match.owner,host_match.owner)
            self.assertGreater(client_match.bomb_cooldown[2],0)
            self.assertAlmostEqual(client_match.runners[2].x,host_match.runners[2].x,places=4)
            guest.stop()
            left=wait_event(host,'peer_left')
            self.assertFalse(host.connected)
        finally:
            if guest:guest.stop()
            host.stop()
