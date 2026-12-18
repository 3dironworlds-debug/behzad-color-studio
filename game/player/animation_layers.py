"""Frame-rate independent turn anticipation and landing impulses.

Purely visual: never updates physics, map ownership, or network snapshots.
"""
from __future__ import annotations
from dataclasses import dataclass
import math


def _ease(value, target, dt, damping):
    return value + (target-value) * (-math.expm1(-damping*dt))


@dataclass
class MotionAccents:
    turn_bank: float = 0.0
    forward_lean: float = 0.0
    foot_impact: float = 0.0
    was_moving: bool = False

    def step(self, dt, moving, heading_delta, *, boosted=False, slowed=False):
        if type(moving) is not bool or type(boosted) is not bool or type(slowed) is not bool:
            raise ValueError('Animation flags must be boolean')
        if any(not math.isfinite(v) for v in (dt,heading_delta)) or not 0 <= dt <= .25:
            raise ValueError('Invalid animation step')
        turn = max(-1.,min(1.,heading_delta/45.))
        self.turn_bank = _ease(self.turn_bank, -8*turn if moving else 0., dt, 7.)
        desired = -9. if moving and boosted else 7. if slowed else -2.5 if moving else 0.
        self.forward_lean = _ease(self.forward_lean, desired, dt, 8.5)
        if self.was_moving and not moving:
            self.foot_impact = 1.0
        self.foot_impact *= math.exp(-dt*13)
        self.was_moving = moving
        return {'turn_bank':self.turn_bank,
                'forward_lean':self.forward_lean,
                'landing_bob':-.055*self.foot_impact}
