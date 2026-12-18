"""Frame-independent visual-only cinematic performance for the four supplied GLB clips.

These are procedural overlays and NOT newly authored skeletal animation clips.
All offsets are relative to the visual mount, never the logical player root.
"""
from __future__ import annotations
from dataclasses import dataclass
import math


def limit(value, lower, upper):
    return max(lower,min(upper,value))


def damp(value, desired, dt, rate):
    if not all(math.isfinite(float(x)) for x in (value,desired,dt,rate)) or not 0<=dt<=.25 or rate<=0:
        raise ValueError('Invalid cinematic frame')
    return value+(desired-value)*(-math.expm1(-rate*dt))


@dataclass(frozen=True)
class CinematicPose:
    pitch: float
    roll: float
    lift: float
    scale: float
    glow: float
    sprint: float
    celebration: float
    defeat: float
    impact: float


class CinematicPerformance:
    """A reusable presentation state machine for both teams in every map/mode."""
    def __init__(self):
        self.sprint=0.
        self.celebration=0.
        self.defeat=0.
        self.impact=0.
        self.power=0.
        self.elapsed=0.
        self._pitch=0.
        self._roll=0.
        self._lift=0.
        self._scale=1.

    def trigger(self, event):
        if event not in ('blast','power','hit','knockback'):
            raise ValueError('Unknown cinematic event')
        if event in ('hit','knockback','blast'):
            self.impact=max(self.impact,1. if event=='knockback' else .8)
        if event in ('power','blast'):
            self.power=max(self.power,1.)

    def update(self, dt, *, moving, boosted, finished, won, now):
        if not all(type(x) is bool for x in (moving,boosted,finished,won)):
            raise ValueError('Cinematic flags must be boolean')
        if not math.isfinite(float(now)) or not 0<=dt<=.25:
            raise ValueError('Invalid cinematic time')
        self.elapsed+=dt
        self.sprint=damp(self.sprint,float(moving and boosted and not finished),dt,8.)
        self.celebration=damp(self.celebration,float(finished and won),dt,5.)
        self.defeat=damp(self.defeat,float(finished and not won),dt,5.)
        self.impact*=math.exp(-7.0*dt)
        self.power*=math.exp(-4.0*dt)
        phase=now*10.5
        pitch=-11.*self.sprint + 6.*self.defeat - 7.*self.impact
        roll=4.*self.sprint*math.sin(phase*.5)+8.*self.celebration*math.sin(now*5.)
        lift=(.14+.10*math.sin(now*9.))*self.celebration + .025*self.sprint*abs(math.sin(phase))-.12*self.defeat + .055*self.impact*math.sin(now*17.)
        scale=1.+.035*self.power+.04*self.celebration
        self._pitch=damp(self._pitch,pitch,dt,9.)
        self._roll=damp(self._roll,roll,dt,8.)
        self._lift=damp(self._lift,lift,dt,8.)
        self._scale=damp(self._scale,scale,dt,8.)
        glow=limit(.4*self.sprint+.55*self.celebration+.9*self.power+.55*self.impact,0.,1.)
        return CinematicPose(self._pitch,self._roll,self._lift,self._scale,glow,
                             self.sprint,self.celebration,self.defeat,self.impact)
