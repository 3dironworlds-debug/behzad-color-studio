"""Validated, gameplay-safe 3D decoration transforms and editor-only layers.

A decoration still occupies exactly one tile in the rules. Local mesh transforms
never change collision, capture, AI, spawn or scoring. No Panda3D dependency.
"""
from __future__ import annotations
from dataclasses import dataclass
from math import isfinite

DEFAULT_LAYER = 'دکور'
DEFAULT_LAYERS = (DEFAULT_LAYER, 'معماری', 'جلوه‌ها')


def _name(value: object) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= 24 or value != value.strip():
        raise ValueError('Invalid layer name')
    if any(ord(ch) < 32 or ch in '/\\' for ch in value):
        raise ValueError('Invalid layer name')
    return value


@dataclass(frozen=True)
class SceneLayer:
    name: str
    visible: bool = True  # Editor visibility only. Never hides gameplay content.
    locked: bool = False

    @classmethod
    def from_dict(cls, source):
        if not isinstance(source, dict) or not isinstance(source.get('name'), str):
            raise ValueError('Invalid scene layer')
        if type(source.get('visible', True)) is not bool or type(source.get('locked', False)) is not bool:
            raise ValueError('Layer flags must be Boolean')
        return cls(_name(source['name']), source.get('visible', True), source.get('locked', False))

    def to_dict(self):
        return dict(name=self.name, visible=self.visible, locked=self.locked)


def parse_layers(raw):
    if raw is None:
        return tuple(SceneLayer(name) for name in DEFAULT_LAYERS)
    if not isinstance(raw, (list, tuple)) or not 1 <= len(raw) <= 12:
        raise ValueError('Scene needs between 1 and 12 layers')
    layers = tuple(SceneLayer.from_dict(p) for p in raw)
    if len({l.name for l in layers}) != len(layers):
        raise ValueError('Duplicated layer name')
    if DEFAULT_LAYER not in {l.name for l in layers}:
        raise ValueError('Scene must retain its default layer')
    return layers


@dataclass(frozen=True)
class DecorTransform:
    offset: tuple[float, float, float] = (0., 0., 0.)
    yaw: float = 0.
    scale: float = 1.
    layer: str = DEFAULT_LAYER

    @classmethod
    def from_object(cls, obj, *, tile_size=1.9, layer_names=DEFAULT_LAYERS):
        if not isinstance(obj, dict):
            raise ValueError('Invalid decorative object')
        transform = obj.get('transform', {})
        if not isinstance(transform, dict) or set(transform) - {'offset', 'yaw', 'scale'}:
            raise ValueError('Invalid object transform')
        offset = transform.get('offset', [0., 0., 0.])
        if not isinstance(offset, (list, tuple)) or len(offset) != 3:
            raise ValueError('Object offset must have 3 components')
        if any(type(v) not in (int, float) for v in offset):
            raise ValueError('Object offset must be numeric')
        result = cls(tuple(map(float, offset)), transform.get('yaw', 0.),
                     transform.get('scale', 1.), obj.get('layer', DEFAULT_LAYER))
        result.validate(tile_size=tile_size, layer_names=layer_names)
        return result

    def validate(self, *, tile_size=1.9, layer_names=DEFAULT_LAYERS):
        if any(not isfinite(v) for v in self.offset):
            raise ValueError('Object offset must be finite')
        if any(abs(v) > tile_size * .45 + 1e-8 for v in self.offset[:2]):
            raise ValueError('Decoration must remain inside its tile')
        if not -.25 <= self.offset[2] <= 3.:
            raise ValueError('Object height offset out of range')
        if (type(self.yaw) not in (int, float) or not isfinite(self.yaw)
                or not -360 <= self.yaw <= 360):
            raise ValueError('Invalid decoration rotation')
        if (type(self.scale) not in (int, float) or not isfinite(self.scale)
                or not .25 <= self.scale <= 3.):
            raise ValueError('Invalid decoration scale')
        if _name(self.layer) not in layer_names:
            raise ValueError('Decoration refers to missing scene layer')
        return True

    def to_object(self, x, y, kind):
        obj = dict(x=x, y=y, kind=kind)
        if self.offset != (0., 0., 0.) or self.yaw != 0. or self.scale != 1.:
            obj['transform'] = dict(offset=[round(v, 4) for v in self.offset],
                                    yaw=round(self.yaw, 3), scale=round(self.scale, 4))
        if self.layer != DEFAULT_LAYER:
            obj['layer'] = self.layer
        return obj
