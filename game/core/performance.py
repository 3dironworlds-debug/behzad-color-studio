"""Predictable pacing for nonessential distant decorative transforms.

Does NOT throttle simulation, snapshots, player animation, particle lifetimes,
or water. Only background geometry far from the playable arena is rate-limited.
"""
from __future__ import annotations
from dataclasses import dataclass
import math


@dataclass
class DecorativePacer:
    frequency: float = 30.0
    elapsed: float = 0.0

    def __post_init__(self):
        if not (math.isfinite(self.frequency) and 10<=self.frequency<=120):
            raise ValueError('Decorative frame rate must be from 10 to 120')

    def advance(self,dt):
        if not math.isfinite(dt) or dt<0:
            raise ValueError('Invalid elapsed time')
        self.elapsed+=min(dt,.25)
        interval=1/self.frequency
        if self.elapsed+1e-9<interval:return 0.0
        used=self.elapsed
        self.elapsed=0.0
        return used
