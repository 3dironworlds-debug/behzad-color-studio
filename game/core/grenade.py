"""Deterministic, authoritative timed explosive for Behzad Color Territory.

Real-world explosive implementation is intentionally not modelled: this module
models only a stylized paint-bomb game ability. All timings are simulated game
seconds; hosts authoritatively create/project detonations and hit points.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from math import isfinite, hypot, sin, cos, radians

@dataclass(frozen=True)
class GrenadeSettings:
    enabled: bool = True
    max_health: int = 100
    fuse: float = 2.0
    radius_tiles: float = 2.25
    damage: int = 80
    cooldown: float = 9.0
    throw_tiles: float = 1.6
    friendly_fire: bool = False

    def validate(self):
        if type(self.enabled) is not bool or type(self.friendly_fire) is not bool:
            raise ValueError('Grenade flags must be boolean')
        if type(self.max_health) is not int or not 50 <= self.max_health <= 300:
            raise ValueError('Health must be between 50 and 300')
        if type(self.damage) is not int or not 1 <= self.damage <= 300:
            raise ValueError('Grenade damage must be between 1 and 300')
        for key,low,high in (('fuse',.5,5.),('radius_tiles',.5,5.),
                             ('cooldown',1.,45.),('throw_tiles',0.,5.)):
            value=getattr(self,key)
            if type(value) not in (float,int) or not isfinite(value) or not low <= value <= high:
                raise ValueError(f'Invalid {key}: expected {low}..{high}')
        return True

    @classmethod
    def from_dict(cls,raw=None):
        raw={} if raw is None else raw
        if not isinstance(raw,dict) or set(raw)-set(cls.__dataclass_fields__):
            raise ValueError('Invalid grenade configuration')
        value=cls(**raw)
        value.validate()
        return value

    def to_dict(self):return asdict(self)


def landing_cell(match,player):
    """Aim forward while never spawning inside an obstacle/outside the board."""
    runner=match.runners[player]
    theta=radians(runner.heading)
    direction=(-sin(theta),cos(theta))
    stride=match.spec.tile_size*match.spec.grenade.throw_tiles
    for scale in (1.,.75,.5,.25,0.):
        pt=match.world_cell(runner.x+direction[0]*stride*scale,
                            runner.y+direction[1]*stride*scale)
        if pt is not None and pt not in match.blocked:
            return pt
    return match.spec.spawns[player-1]


def damage_at(distance,radius,maximum):
    if distance>radius:return 0
    # Powerful center, deliberate falloff to a minimum outer splash.
    return max(1,round(maximum*(1-.67*distance/max(radius,.0001))))
