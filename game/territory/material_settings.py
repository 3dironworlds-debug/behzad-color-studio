"""Bounded, versioned per-map material overrides for Color Territory scenery.

No arbitrary shader code or user supplied file paths are accepted from maps/LAN.
Existing maps without `materials` render exactly as before.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
import math
import re

SLOTS = ('deck', 'crystal', 'column', 'crate',
         'terrain_grass', 'terrain_rock', 'terrain_sand',
         'terrain_road', 'terrain_water')
SLOT_LABELS = {
    'deck': 'کاشی‌های میدان', 'crystal': 'کریستال',
    'column': 'ستون', 'crate': 'جعبه',
    'terrain_grass': 'زمین چمنی', 'terrain_rock': 'زمین سنگی',
    'terrain_sand': 'زمین شنی', 'terrain_road': 'جاده',
    'terrain_water': 'بستر رود',
}
TEXTURES = ('none', 'checker', 'stone', 'brushed', 'grid', 'stripes')
SHADERS = ('lit', 'unlit', 'emissive')
FORMAT_VERSION = 1
_HEX = re.compile(r'^#[0-9a-fA-F]{6}$')


def rgb(value: str) -> tuple[float, float, float]:
    if type(value) is not str or not _HEX.fullmatch(value):
        raise ValueError('Color must be #RRGGBB')
    return tuple(int(value[j:j+2], 16) / 255. for j in (1,3,5))


@dataclass(frozen=True)
class MaterialStyle:
    tint: str = '#FFFFFF'
    texture: str = 'none'
    metallic: float = 0.15
    roughness: float = 0.55
    opacity: float = 1.0
    glow: float = 0.0
    glow_color: str = '#FFFFFF'
    shader: str = 'lit'

    @classmethod
    def from_dict(cls, payload=None):
        if payload is None: payload = {}
        if not isinstance(payload, dict):
            raise ValueError('Material style must be an object')
        if set(payload) - set(cls.__dataclass_fields__):
            raise ValueError('Unknown material property')
        values = dict(payload)
        for name in ('tint', 'glow_color'):
            color = values.get(name, getattr(cls, name))
            rgb(color)
            values[name] = color.upper()
        for name in ('metallic', 'roughness', 'opacity', 'glow'):
            value = values.get(name, getattr(cls, name))
            if type(value) not in (float,int) or not math.isfinite(value):
                raise ValueError('Material parameter must be finite number: '+name)
            lo, hi = {'metallic':(0,1), 'roughness':(.04,1),
                      'opacity':(.45,1), 'glow':(0,2)}[name]
            if not lo <= value <= hi:
                raise ValueError('Material parameter out of range: '+name)
            values[name] = round(float(value), 4)
        for name, allowed in (('texture', TEXTURES), ('shader', SHADERS)):
            value = values.get(name, getattr(cls, name))
            if type(value) is not str or value not in allowed:
                raise ValueError('Unsupported material '+name)
            values[name] = value
        return cls(**values)

    def to_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class MaterialLibrary:
    """Tuple structure makes a validated library immutable after parsing."""
    slots: tuple[tuple[str,MaterialStyle], ...] = ()

    @classmethod
    def from_dict(cls, value=None):
        if value is None: value = {}
        if not isinstance(value, dict):
            raise ValueError('Materials must be an object')
        if set(value) - {'version','slots'}:
            raise ValueError('Unknown materials document field')
        if type(value.get('version',FORMAT_VERSION)) is not int or value.get('version',FORMAT_VERSION)!=FORMAT_VERSION:
            raise ValueError('Unknown material document version')
        slots = value.get('slots',{})
        if not isinstance(slots,dict) or len(slots)>len(SLOTS):
            raise ValueError('Materials slots must be a bounded object')
        if set(slots)-set(SLOTS):
            raise ValueError('Unknown material slot')
        return cls(tuple((key,MaterialStyle.from_dict(slots[key])) for key in SLOTS if key in slots))

    def to_dict(self):
        return {'version':FORMAT_VERSION,
                'slots':{key: value.to_dict() for key,value in self.slots}}

    def get(self, slot):
        if slot not in SLOTS:raise ValueError('Unknown material slot')
        return dict(self.slots).get(slot)

    def with_style(self,slot,style):
        if slot not in SLOTS:raise ValueError('Unknown material slot')
        data=self.to_dict()
        if style is None:
            data['slots'].pop(slot,None)
        else:
            parsed=MaterialStyle.from_dict(style.to_dict() if isinstance(style,MaterialStyle) else style)
            data['slots'][slot]=parsed.to_dict()
        return MaterialLibrary.from_dict(data)
