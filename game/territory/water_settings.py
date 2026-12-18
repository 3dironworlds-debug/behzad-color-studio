"""Versioned, validated, per-map ocean art direction controls.

All water controls are visual; no collision/gameplay side effects. The small
scalar ranges prevent pathological geometry/performance settings from maps.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
import math

CONTROLS = {
    'amplitude': ('ارتفاع موج', .01, 1.5, .36),
    'wavelength': ('طول موج', 2., 32., 9.5),
    'wave_speed': ('سرعت حرکت موج', .05, 5., 1.15),
    'choppiness': ('تیزی قله موج', .0, 1., .56),
    'direction': ('زاویه موج (درجه)', 0., 360., 38.),
    'detail': ('جزئیات موج‌های ریز', .0, 2., 1.05),
    'normal_strength': ('قدرت ناهمواری سطح', .0, 3., 1.3),
    'reflectivity': ('میزان بازتاب آسمان', .0, 1., .64),
    'roughness': ('زبری سطح آب', .04, 1., .29),
    'foam': ('مقدار کف سفید موج', .0, 2.5, .72),
    'foam_threshold': ('آستانه تشکیل کف', .0, 1., .64),
    'sparkle': ('درخشش‌های خورشیدی', .0, 2., 1.12),
    'opacity': ('شفافیت آب', .6, 1., 1.),
    'extent': ('وسعت آب اطراف زمین', 8., 90., 34.),
    'mesh_step': ('اندازه شبکه هندسی', .5, 4., 1.25),
    'animation_fps': ('نرخ انیمیشن آب', 10., 60., 30.),
    'shore_foam': ('کف آب کنار سکو', .0, 2., .8),
    'depth_tint': ('شدت آبی تیره عمق', 0., 1., .53),
}
DEFAULTS = {key: values[3] for key, values in CONTROLS.items()}
PALETTES = {
    'ocean': ('#07385f','#48a7cb','#b1e8ef'),
    'tropical': ('#075264','#43bac6','#c8f4e6'),
    'arctic': ('#214b74','#76bbd9','#e8faff'),
    'neon': ('#111d5e','#398de4','#a2ddff'),
    'sunset': ('#40335e','#af89ab','#ffe1c7'),
}

@dataclass(frozen=True)
class WaterSettings:
    amplitude: float = .36
    wavelength: float = 9.5
    wave_speed: float = 1.15
    choppiness: float = .56
    direction: float = 38.
    detail: float = 1.05
    normal_strength: float = 1.3
    reflectivity: float = .64
    roughness: float = .29
    foam: float = .72
    foam_threshold: float = .64
    sparkle: float = 1.12
    opacity: float = 1.
    extent: float = 34.
    mesh_step: float = 1.25
    animation_fps: float = 30.
    shore_foam: float = .8
    depth_tint: float = .53
    palette: str = 'ocean'
    shader: bool = True

    @classmethod
    def from_dict(cls, data=None):
        if data is None: data={}
        if not isinstance(data,dict):raise ValueError('water_settings must be an object')
        unknown=set(data)-set(CONTROLS)-{'palette','shader'}
        if unknown:raise ValueError('Unknown water settings: '+str(sorted(unknown)))
        values={}
        for name,(label,minimum,maximum,default) in CONTROLS.items():
            value=data.get(name,default)
            if isinstance(value,bool) or not isinstance(value,(int,float)):
                raise ValueError(f'Water {name} must be a number')
            value=float(value)
            if not math.isfinite(value) or not minimum<=value<=maximum:
                raise ValueError(f'Water {name} out of range ({minimum}..{maximum})')
            values[name]=value
        palette=data.get('palette','ocean')
        if palette not in PALETTES:raise ValueError('Unknown water palette')
        shader=data.get('shader',True)
        if type(shader) is not bool:raise ValueError('shader must be boolean')
        return cls(**values,palette=palette,shader=shader)

    def to_dict(self): return asdict(self)


def rgb(hex_color):
    value=hex_color.lstrip('#')
    return tuple(int(value[j:j+2],16)/255 for j in (0,2,4))


def gerstner_height(x,y,t,settings=WaterSettings()):
    """CPU fallback and deterministic cross-platform water test target."""
    a=settings.amplitude
    k=2*math.pi/settings.wavelength
    angle=math.radians(settings.direction)
    direction=(math.cos(angle),math.sin(angle))
    total=0.
    for weight,frequency,speed,phase,dx,dy in (
        (.53,1.,1.,0.,direction[0],direction[1]),
        (.25,1.71,.81,1.9,-direction[1],direction[0]),
        (.14,2.43,1.31,2.7,.71,.71),
        (.08,3.89,1.74,-.8,-.96,.28),
    ):
        theta=k*frequency*(dx*x+dy*y)-settings.wave_speed*speed*t+phase
        total+=weight*math.sin(theta)
    return a*total


def gerstner_height_gradient(x, y, t, settings=WaterSettings()):
    """Same four waves as gerstner_height(), plus dHeight/dX and dHeight/dY.

    A single evaluation provides the CPU fallback with physical slope normals.
    The function is pure so it can be checked without Panda3D or a GPU.
    """
    a = settings.amplitude
    k = 2 * math.pi / settings.wavelength
    angle = math.radians(settings.direction)
    direction = (math.cos(angle), math.sin(angle))
    height = grad_x = grad_y = 0.0
    for weight, frequency, speed, phase, dx, dy in (
        (.53, 1., 1., 0., direction[0], direction[1]),
        (.25, 1.71, .81, 1.9, -direction[1], direction[0]),
        (.14, 2.43, 1.31, 2.7, .71, .71),
        (.08, 3.89, 1.74, -.8, -.96, .28),
    ):
        theta = k * frequency * (dx*x + dy*y) - settings.wave_speed*speed*t + phase
        amp = a * weight
        height += amp * math.sin(theta)
        factor = amp * k * frequency * math.cos(theta)
        grad_x += factor * dx
        grad_y += factor * dy
    return height, grad_x, grad_y
