"""Validated per-map lighting, weather and fire effects; no Panda3D dependency.

Designed for old JSON compatibility and hostile LAN map input. Visual effects do
not change game rules or score and have explicit emission/visibility budgets.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict, fields
from math import isfinite

SCENE_LIMITS = {
    'sun_intensity':(0.0,2.0),
    'ambient_intensity':(0.15,1.75),
    'fill_intensity':(0.,1.7),
    'light_warmth':(-1.,1.),
    'fog_density':(0.,0.03),
    'metal_shine':(4.,128.),
    'rain_intensity':(0.,1.),
    'rain_wind':(-12.,12.),
    'rain_speed':(5.,45.),
    'rain_radius':(8.,65.),
    'fire_intensity':(0.,1.),
    'explosion_scale':(.5,2.8),
    'smoke_intensity':(0.,1.),
    'spark_intensity':(0.,1.),
}
BOOL_KEYS=('rain_enabled','fire_enabled','impact_fx_enabled','lightning_enabled')

@dataclass(frozen=True)
class SceneSettings:
    sun_intensity:float=1.
    ambient_intensity:float=1.
    fill_intensity:float=1.
    light_warmth:float=.12
    fog_density:float=.002
    metal_shine:float=52.
    rain_enabled:bool=False
    rain_intensity:float=.38
    rain_wind:float=1.2
    rain_speed:float=21.
    rain_radius:float=32.
    fire_enabled:bool=True
    fire_intensity:float=.75
    explosion_scale:float=1.
    smoke_intensity:float=.6
    spark_intensity:float=.8
    impact_fx_enabled:bool=True
    lightning_enabled:bool=False
    rain_seed:int=8317

    def to_dict(self)->dict:return asdict(self)

    @classmethod
    def from_dict(cls, data=None)->'SceneSettings':
        if data is None:data={}
        if not isinstance(data,dict):raise ValueError('scene_settings must be an object')
        valid={f.name for f in fields(cls)}
        if set(data)-valid:raise ValueError('Unrecognized scene setting: '+','.join(sorted(set(data)-valid)))
        values={}
        for key,(lo,hi) in SCENE_LIMITS.items():
            raw=data.get(key,getattr(cls(),key))
            if type(raw) not in (float,int) or not isfinite(raw) or not lo<=raw<=hi:
                raise ValueError(f'{key} must be a finite number within {lo}..{hi}')
            values[key]=float(raw)
        for key in BOOL_KEYS:
            raw=data.get(key,getattr(cls(),key))
            if type(raw) is not bool:raise ValueError(f'{key} must be boolean')
            values[key]=raw
        seed=data.get('rain_seed',cls().rain_seed)
        if type(seed) is not int or not 0<=seed<=2**31-1:
            raise ValueError('rain_seed must be a nonnegative 32-bit integer')
        values['rain_seed']=seed
        return cls(**values)

PRESETS={
    'Daylight':{'sun_intensity':1.25,'ambient_intensity':.9,'light_warmth':.25,'fog_density':.001,'rain_enabled':False},
    'Sunset':{'sun_intensity':.77,'ambient_intensity':.62,'light_warmth':.83,'fog_density':.005,'rain_enabled':False},
    'Neon Night':{'sun_intensity':.23,'ambient_intensity':.55,'fill_intensity':1.35,'light_warmth':-.47,'fog_density':.009,'rain_enabled':False},
    'Rainstorm':{'sun_intensity':.42,'ambient_intensity':.63,'fog_density':.008,'rain_enabled':True,'rain_intensity':.8,'rain_wind':4.0},
    'Fire Festival':{'fire_enabled':True,'fire_intensity':1.,'explosion_scale':1.5,'spark_intensity':1.,'smoke_intensity':.8},
}

# Bounded quality tiers used by every weather/pyrotechnic emitter.
EFFECT_BUDGET={'balanced':dict(rain=155,fire=90,smoke=55,lights=2),
               'high':dict(rain=310,fire=170,smoke=95,lights=3)}

def effect_budget(quality:str)->dict:
    return EFFECT_BUDGET['high' if str(quality).lower()=='high' else 'balanced'].copy()
