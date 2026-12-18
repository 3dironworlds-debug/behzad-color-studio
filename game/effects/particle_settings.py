"""Versioned, bounded, map-specific particle editor data (no Panda3D import).

Only predefined effect IDs and scalar values are allowed. Profiles affect visuals
only; authoritative damage/physics/network timings are never touched.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from math import isfinite
import re

VERSION = 1
SLOTS = ('claim', 'blast', 'grenade', 'flame', 'smoke', 'spark', 'rain')
LABELS = {
    'claim': 'پاشش و تصرف رنگ', 'blast': 'انفجار رنگ و قدرت‌ها',
    'grenade': 'بمب زمان‌دار', 'flame': 'شعله‌های آتش',
    'smoke': 'دود و بخار', 'spark': 'جرقه و ذرات نور',
    'rain': 'قطرات باران',
}
RANGES = {
    'density': (0., 2.), 'speed': (.2, 2.5),
    'lifetime': (.25, 2.5), 'size': (.25, 2.5),
    'gravity': (0., 2.), 'opacity': (.1, 1.), 'spread': (.25, 2.),
}
_HEX = re.compile(r'^#[0-9a-fA-F]{6}$')


def color_rgb(text):
    if type(text) is not str or _HEX.fullmatch(text) is None:
        raise ValueError('Particle tint must be a six-digit #RRGGBB color')
    return tuple(int(text[i:i+2], 16)/255. for i in (1,3,5))


@dataclass(frozen=True)
class ParticleStyle:
    density: float = 1.0
    speed: float = 1.0
    lifetime: float = 1.0
    size: float = 1.0
    gravity: float = 1.0
    opacity: float = 1.0
    spread: float = 1.0
    tint: str = '#FFFFFF'

    @classmethod
    def from_dict(cls, payload=None):
        if payload is None:
            payload = {}
        if type(payload) is not dict or set(payload)-set(cls.__dataclass_fields__):
            raise ValueError('Invalid particle style fields')
        values = {}
        for key,(low,high) in RANGES.items():
            raw = payload.get(key, getattr(cls(), key))
            if type(raw) not in (float,int) or not isfinite(raw) or not low <= raw <= high:
                raise ValueError(f'Particle {key} must be a finite number in {low}..{high}')
            values[key] = round(float(raw), 4)
        tint = payload.get('tint', cls().tint)
        color_rgb(tint)
        values['tint'] = tint.upper()
        return cls(**values)

    def to_dict(self):
        return asdict(self)

    def tint_color(self, base):
        rgb = color_rgb(self.tint)
        return tuple(min(1.,max(0.,float(base[i])*rgb[i])) for i in range(3)) + (
            max(0.,min(1.,float(base[3])*self.opacity)),)

    def velocity(self, xyz):
        return tuple(float(xyz[i])*self.speed*(self.spread if i<2 else 1.) for i in range(3))

    def particle_count(self, base, limit):
        """Bound per event by the original tier cap, regardless of user density."""
        return min(int(limit), max(0,round(int(base)*self.density)))


@dataclass(frozen=True)
class ParticleLibrary:
    slots: tuple[tuple[str,ParticleStyle], ...] = ()

    @classmethod
    def from_dict(cls, payload=None):
        if payload is None: payload = {}
        if type(payload) is not dict or set(payload)-{'version','slots'}:
            raise ValueError('Invalid particle library document')
        if type(payload.get('version', VERSION)) is not int or payload.get('version', VERSION)!=VERSION:
            raise ValueError('Unsupported particle profile format')
        slots = payload.get('slots', {})
        if type(slots) is not dict or len(slots)>len(SLOTS) or set(slots)-set(SLOTS):
            raise ValueError('Unknown particle effect slot')
        return cls(tuple((key,ParticleStyle.from_dict(slots[key])) for key in SLOTS if key in slots))

    def to_dict(self):
        return {'version':VERSION, 'slots':{key:style.to_dict() for key,style in self.slots}}

    def get(self, slot):
        if slot not in SLOTS:raise ValueError('Unknown particle effect slot')
        return dict(self.slots).get(slot, ParticleStyle())

    def with_style(self,slot,style):
        if slot not in SLOTS:raise ValueError('Unknown particle effect slot')
        result = self.to_dict()
        if style is None:result['slots'].pop(slot,None)
        else:
            value = style.to_dict() if isinstance(style, ParticleStyle) else style
            result['slots'][slot] = ParticleStyle.from_dict(value).to_dict()
        return ParticleLibrary.from_dict(result)
