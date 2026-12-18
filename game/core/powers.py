"""Validated per-level power-up parameters (pure Python, LAN serializable)."""
from dataclasses import dataclass, asdict
from math import isfinite

ABILITIES = (
    'spray','shield','speed','trap','chain',
    'airstrike','missile','allies',
    'tornado','orbital_laser','dome','reclaim_wave',
    'color_virus','freeze_opponent','emp_storm','teleport_portal',
    'meteor_shower','paint_drones','hologram_decoys','giant_robot'
)
COOLDOWNS = {
    'spray': 6.0, 'shield': 19.0, 'speed': 17.0, 'trap': 13.0, 'chain': 25.0,
    'airstrike': 38.0, 'missile': 32.0, 'allies': 35.0,
    'tornado': 41.0, 'orbital_laser': 46.0, 'dome': 28.0, 'reclaim_wave': 24.0,
    'color_virus': 29.0, 'freeze_opponent': 27.0, 'emp_storm': 34.0, 'teleport_portal': 23.0,
    'meteor_shower': 39.0, 'paint_drones': 31.0, 'hologram_decoys': 30.0, 'giant_robot': 52.0,
}

@dataclass(frozen=True)
class PowerSettings:
    spray: bool = True
    shield: bool = True
    speed: bool = True
    trap: bool = True
    chain: bool = True
    tornado: bool = True
    orbital_laser: bool = True
    dome: bool = True
    reclaim_wave: bool = True
    color_virus: bool = True
    freeze_opponent: bool = True
    emp_storm: bool = True
    teleport_portal: bool = True
    meteor_shower: bool = True
    paint_drones: bool = True
    hologram_decoys: bool = True
    giant_robot: bool = True
    spray_range: int = 4
    shield_duration: float = 5.0
    speed_duration: float = 5.0
    speed_multiplier: float = 1.7
    trap_duration: float = 14.0
    trap_slow_duration: float = 3.0
    chain_radius: int = 2
    double_score: bool = True

    @classmethod
    def from_dict(cls, value):
        if value is None:return cls()
        if not isinstance(value, dict):raise ValueError('Power settings must be an object')
        fields=cls.__dataclass_fields__
        if set(value)-set(fields):raise ValueError('Unknown power setting')
        obj=cls(**{k:value[k] for k in value})
        obj.validate()
        return obj

    def to_dict(self): return asdict(self)

    def validate(self):
        for key in ('spray','shield','speed','trap','chain','tornado','orbital_laser','dome',
                    'reclaim_wave','color_virus','freeze_opponent','emp_storm','teleport_portal',
                    'meteor_shower','paint_drones','hologram_decoys','giant_robot','double_score'):
            if type(getattr(self,key)) is not bool:raise ValueError('Power flags must be boolean')
        limits={'spray_range':(1,7),'shield_duration':(.5,12.),
                'speed_duration':(.5,12.), 'speed_multiplier':(1.1,3.0),
                'trap_duration':(2.,35.),'trap_slow_duration':(.5,10.),
                'chain_radius':(1,3)}
        for key,(low,high) in limits.items():
            value=getattr(self,key)
            if type(value) not in (int,float) or not isfinite(value) or not low<=value<=high:
                raise ValueError('Invalid '+key)
            if key in ('spray_range','chain_radius') and type(value) is not int:
                raise ValueError('Integer required: '+key)
