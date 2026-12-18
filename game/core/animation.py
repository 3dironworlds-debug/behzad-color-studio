"""Frame-rate independent easing for Color Territory character presentation.

Gameplay movement remains authoritative in Match. These are VISUAL offsets
only; their outputs never affect hitboxes, scoring, LAN packets or movement.
"""
from __future__ import annotations
import math
from dataclasses import dataclass


def damp(current, target, dt, responsiveness=9.0):
    if not (math.isfinite(dt) and 0 <= dt <= 0.25):
        raise ValueError('Invalid animation frame delta')
    return current+(target-current)*(-math.expm1(-responsiveness*dt))


@dataclass
class RunnerMotion:
    activity: float = 0.0
    stride: float = 0.0
    bounce: float = 0.0

    def advance(self,dt, moving, *, boosted=False, slowed=False):
        target=1.0 if moving else 0.0
        self.activity=max(0.,min(1.,damp(self.activity,target,dt,11.0)))
        cadence=11.5*(1.34 if boosted else 0.72 if slowed else 1.0)
        self.stride=(self.stride+dt*(2.2+cadence*self.activity))%(math.tau)
        wave=math.sin(self.stride)
        self.bounce=(.04+.14*abs(wave))*self.activity
        return {
            'activity':self.activity,
            'leg_angle':wave*27*self.activity,
            'arm_angle':-wave*21*self.activity,
            'bounce':self.bounce,
            'bank':math.cos(self.stride)*2.4*self.activity,
            'head':math.sin(self.stride*.52)*1.5*self.activity,
        }
