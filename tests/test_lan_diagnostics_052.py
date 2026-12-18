"""Local-loopback diagnostics, no Internet or external server required."""
import socket
import time
import unittest
from game.network.lan import LanSession
from game.network.protocol import input_message


def wait(session, target, timeout=3):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        for event in session.poll():
            if event.get('type')==target:return event
            if event.get('type')=='error':raise AssertionError(event)
        time.sleep(.02)
    raise AssertionError('LAN event missing: '+target)


class DiagnosticsTests(unittest.TestCase):
    def test_counters_are_snapshots_and_default_to_zero(self):
        s=LanSession('client')
        data=s.diagnostics()
        self.assertEqual(data['bytes_received'],0)
        self.assertEqual(data['bytes_sent'],0)
        self.assertEqual(data['role'],'client')
        self.assertIsNone(data['seconds_since_rx'])
        s._received(b'{"type":"example"}')
        self.assertGreater(s.diagnostics()['bytes_received'],0)
        self.assertEqual(s.diagnostics()['frames_received'],1)
        self.assertGreaterEqual(s.diagnostics()['seconds_since_rx'],0)

    def test_loopback_packets_are_counted(self):
        sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close()
        host=LanSession('host',port=port,discovery=False).start()
        guest=None
        try:
            wait(host,'listening')
            guest=LanSession('client',host='127.0.0.1',port=port,discovery=False).start()
            wait(guest,'connected');wait(host,'peer_joined')
            guest.send(input_message(1,0))
            wait(host,'input')
            self.assertGreater(host.diagnostics()['bytes_received'],0)
            self.assertGreater(guest.diagnostics()['bytes_sent'],0)
        finally:
            if guest:guest.stop()
            host.stop()
