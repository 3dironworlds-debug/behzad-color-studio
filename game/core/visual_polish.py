"""Optional visual-only secondary robot motion (no game-state side effects)."""
from __future__ import annotations
from dataclasses import dataclass
import math


def smoothstep(edge0: float,edge1: float,x: float) -> float:
    if not (math.isfinite(edge0) and math.isfinite(edge1) and math.isfinite(x)) or edge1 <= edge0:
        raise ValueError('Invalid smoothstep input')
    t=max(0.,min(1.,(x-edge0)/(edge1-edge0)))
    return t*t*(3-2*t)

@dataclass(frozen=True)
class SecondaryPose:
    torso_roll: float
    helmet_yaw: float
    knee_bend: float
    idle_breath: float
    heel_lift_left: float
    heel_lift_right: float


def secondary_pose(stride: float,activity: float,seconds: float,*,boosted=False,slowed=False) -> SecondaryPose:
    """Procedural gait: planted feet + subtle secondary helmet inertia."""
    if not all(isinstance(x,(int,float)) and math.isfinite(x) for x in (stride,activity,seconds)):
        raise ValueError('Nonfinite animation input')
    motion=max(0.,min(1.,activity))
    wave=math.sin(stride)
    lift_l=max(0.,wave)**1.55 * motion
    lift_r=max(0.,-wave)**1.55 * motion
    cadence=1.4 if boosted else .65 if slowed else 1.
    return SecondaryPose(
        torso_roll=2.9*math.cos(stride)*motion,
        helmet_yaw=1.6*math.sin(seconds*1.9)*(1-motion)+2.8*math.sin(stride-.25)*motion,
        knee_bend=6.0*motion+8.0*abs(wave)*motion,
        idle_breath=.015*math.sin(seconds*2.7)*(1-motion),
        heel_lift_left=.075*lift_l*cadence,
        heel_lift_right=.075*lift_r*cadence,
    )
