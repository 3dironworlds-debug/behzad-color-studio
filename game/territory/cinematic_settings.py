"""Bounded, strictly visual cinematic configuration for individual game maps.

No Panda3D dependency here. Legacy levels opt out and look exactly as before.
No paths, executable code, LUT files, or arbitrary shader text cross LAN.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict, fields
from math import isfinite, sin, pi

LIMITS = {
    'time_hour': (0.0, 24.0),
    'cycle_seconds': (45.0, 2400.0),
    'sun_rotation': (-180.0, 180.0),
    'haze_strength': (0.0, 2.0),
    'bloom_intensity': (0.0, 1.75),
    'camera_fov': (42.0, 85.0),
    'impact_shake': (0.0, 1.0),
}
BOOLEAN_KEYS=('enabled', 'cycle_enabled', 'bloom_enabled')
HAZE_STYLES=('theme', 'golden', 'cool', 'violet')
HAZE_NAMES={'theme':'رنگ محیط', 'golden':'طلایی', 'cool':'آبی مه‌آلود', 'violet':'بنفش نئونی'}
PRESETS={
    'day': dict(time_hour=12., cycle_enabled=False, haze_strength=.75, bloom_intensity=.35),
    'sunset': dict(time_hour=18.3, cycle_enabled=False, haze_strength=1.1, bloom_intensity=.65, haze_style='golden'),
    'night': dict(time_hour=23., cycle_enabled=False, haze_strength=.9, bloom_intensity=.85, haze_style='cool'),
    'cycle': dict(time_hour=7., cycle_enabled=True, cycle_seconds=180., haze_strength=1.),
}
PRESET_NAMES={'day':'روز آفتابی', 'sunset':'غروب گرم', 'night':'شب نئونی', 'cycle':'چرخهٔ روز و شب'}

@dataclass(frozen=True)
class CinematicSettings:
    enabled: bool=False
    time_hour: float=15.
    cycle_enabled: bool=False
    cycle_seconds: float=180.
    sun_rotation: float=0.
    haze_strength: float=1.
    haze_style: str='theme'
    bloom_enabled: bool=False
    bloom_intensity: float=.6
    camera_fov: float=62.
    impact_shake: float=.25

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data=None):
        if data is None:data={}
        if not isinstance(data,dict):raise ValueError('cinematic_settings must be an object')
        allowed={field.name for field in fields(cls)}
        if set(data)-allowed:raise ValueError('Unknown cinematic setting: '+', '.join(sorted(set(data)-allowed)))
        values={}
        defaults=cls()
        for key in BOOLEAN_KEYS:
            raw=data.get(key,getattr(defaults,key))
            if type(raw) is not bool:raise ValueError(key+' must be boolean')
            values[key]=raw
        for key,(low,high) in LIMITS.items():
            raw=data.get(key,getattr(defaults,key))
            if type(raw) not in (int,float) or not isfinite(raw) or not low<=raw<=high:
                raise ValueError(f'{key} must be finite and within {low}..{high}')
            values[key]=float(raw)
        style=data.get('haze_style',defaults.haze_style)
        if type(style) is not str or style not in HAZE_STYLES:
            raise ValueError('Invalid haze_style')
        values['haze_style']=style
        return cls(**values)


def cinematic_frame(settings:CinematicSettings, hour:float, base_haze=(.28,.42,.65)) -> dict:
    """Pure 24-hour sky/light palette; safe, deterministic and visually bounded."""
    if not isinstance(settings,CinematicSettings):raise TypeError('CinematicSettings required')
    if type(hour) not in (float,int) or not isfinite(hour):raise ValueError('Invalid hour')
    if len(base_haze)!=3 or any(type(c) not in (float,int) or not isfinite(c) or not 0<=c<=2 for c in base_haze):
        raise ValueError('Invalid haze RGB')
    # 6 AM sunrise, 6 PM sunset. Smooth twilight, nonzero fill at night.
    height=sin(2*pi*((hour%24)-6.)/24.)
    daylight=max(0.,min(1.,(height+.15)/.55))
    daylight=daylight*daylight*(3.-2.*daylight)
    golden=max(0.,1.-abs(height)/.42) if height>=-.25 else 0.
    ambient=.23+.77*daylight
    direct=.04+.96*daylight
    fill=.37+.63*daylight
    warmth=(1.,1.-.23*golden,1.-.44*golden)
    sky=(.26+.74*daylight,.31+.69*daylight,.53+.47*daylight)
    colors={
        'theme':tuple(float(v) for v in base_haze),
        'golden':(.84,.46,.25),
        'cool':(.23,.42,.68),
        'violet':(.48,.27,.72),
    }
    haze=colors[settings.haze_style]
    # Zero means horizon; avoid a sun directly under the floor for reliable shadows.
    elevation=10.+max(0.,height)*52.
    heading=-37.+settings.sun_rotation+((hour%24)-12.)*4.0
    return dict(daylight=daylight, direct=direct, ambient=ambient, fill=fill,
                warmth=warmth, sky=sky, haze=haze, sun_elevation=elevation,
                sun_heading=heading, hour=hour%24)
