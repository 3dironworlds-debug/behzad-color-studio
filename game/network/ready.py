"""Host-authoritative ready checks for the dedicated two-player Color Territory LAN lobby.

This is lobby-only state, never gameplay state.  A guest may only change its own
ready flag; a host may only change its own flag and issue start if BOTH are ready.
"""
from __future__ import annotations
from dataclasses import dataclass


def checked_ready(value):
    if type(value) is not bool:
        raise ValueError('LAN ready flag must be a boolean')
    return value


@dataclass
class RoomReady:
    host: bool = False
    guest: bool = False

    def set_host(self, value):
        self.host = checked_ready(value)

    def set_guest(self, value):
        self.guest = checked_ready(value)

    def reset_guest(self):
        self.guest = False

    def can_start(self, peer_connected):
        return bool(peer_connected and self.host and self.guest)

    def snapshot(self):
        return {'type': 'lobby_ready_state', 'host_ready': self.host,
                'guest_ready': self.guest}

    def receive_snapshot(self, payload):
        if payload.get('type') != 'lobby_ready_state':
            raise ValueError('Incorrect ready snapshot')
        host=checked_ready(payload.get('host_ready'))
        guest=checked_ready(payload.get('guest_ready'))
        self.host, self.guest=host,guest
