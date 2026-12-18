"""Map-authored, bounded bot behavior configuration (data only, no scripts).

The AI is only active in the existing solo-versus-computer mode. Settings travel
with the validated map; no executable code or filesystem paths are permitted.
"""
from __future__ import annotations
from dataclasses import dataclass
from math import isfinite

BEHAVIORS=('balanced','aggressive','defensive','patrol')
BEHAVIOR_NAMES={
    'balanced':'متعادل', 'aggressive':'تهاجمی',
    'defensive':'دفاعی', 'patrol':'گشت‌زنی',
}
MAX_WAYPOINTS=16

@dataclass(frozen=True)
class AISettings:
    enabled: bool=False  # old maps preserve bot's original algorithms
    behavior: str='balanced'
    replan_seconds: float=.48
    chase_factor: float=.65
    prefer_special: float=.95
    use_powers: bool=True
    retreat_health: int=20
    waypoints: tuple[tuple[int,int], ...]=()

    @classmethod
    def from_dict(cls, raw:dict | None, width:int=14, height:int=10,
                  blocked=()):
        if raw is None:return cls()
        allowed={'version','enabled','behavior','replan_seconds','chase_factor',
                 'prefer_special','use_powers','retreat_health','waypoints'}
        if not isinstance(raw,dict) or set(raw)-allowed or raw.get('version')!=1 or type(raw.get('version')) is not int:
            raise ValueError('Invalid AI configuration/version')
        enabled=raw.get('enabled',False)
        powers=raw.get('use_powers',True)
        if type(enabled) is not bool or type(powers) is not bool:
            raise ValueError('AI switches must be Boolean')
        mode=raw.get('behavior','balanced')
        if type(mode) is not str or mode not in BEHAVIORS:
            raise ValueError('Unknown AI behavior')
        numbers={}
        for key,low,high,default in (
            ('replan_seconds',.1,3.,.48),('chase_factor',0.,3.,.65),
            ('prefer_special',0.,4.,.95)):
            value=raw.get(key,default)
            if type(value) not in (int,float) or not isfinite(value) or not low<=value<=high:
                raise ValueError('Invalid AI parameter: '+key)
            numbers[key]=float(value)
        health=raw.get('retreat_health',20)
        if type(health) is not int or not 0<=health<=100:
            raise ValueError('Invalid AI retreat threshold')
        points=raw.get('waypoints',[])
        if not isinstance(points,list) or len(points)>MAX_WAYPOINTS:
            raise ValueError('AI patrol requires at most 16 points')
        obstacles=set(tuple(p) for p in blocked)
        parsed=[]
        for point in points:
            if (not isinstance(point,(list,tuple)) or len(point)!=2 or
                any(type(coord) is not int for coord in point)):
                raise ValueError('Invalid AI patrol point')
            x,y=point
            if not (0<=x<width and 0<=y<height) or (x,y) in obstacles:
                raise ValueError('AI patrol point is blocked or out of bounds')
            if (x,y) in parsed:raise ValueError('Duplicate AI patrol point')
            parsed.append((x,y))
        if enabled and mode=='patrol' and not parsed:
            raise ValueError('Patrol mode requires at least one waypoint')
        return cls(enabled,mode,**numbers,use_powers=powers,
                   retreat_health=health,waypoints=tuple(parsed))

    def to_dict(self):
        return dict(version=1,enabled=self.enabled,behavior=self.behavior,
                    replan_seconds=self.replan_seconds,chase_factor=self.chase_factor,
                    prefer_special=self.prefer_special,use_powers=self.use_powers,
                    retreat_health=self.retreat_health,
                    waypoints=[list(point) for point in self.waypoints])
