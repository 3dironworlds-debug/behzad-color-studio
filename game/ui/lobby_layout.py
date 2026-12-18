"""Stable, resolution-aware layout for the *Color Territory* lobby.

All rectangles are in aspect2d-normalised local coordinates.  The full lobby
is scaled as a unit when a display is narrower than 16:9, instead of stacking
all the controls on top of a text-bearing splash image.
"""
from __future__ import annotations
from dataclasses import dataclass

VERSION='0.17.11.2'

@dataclass(frozen=True)
class Area:
    x: float
    z: float
    width: float
    height: float
    @property
    def bounds(self):
        return (self.x-self.width/2, self.x+self.width/2,
                self.z-self.height/2, self.z+self.height/2)
    def intersects(self,other:'Area')->bool:
        l,r,b,t=self.bounds
        ol,orr,ob,ot=other.bounds
        return max(l,ol)<min(r,orr) and max(b,ob)<min(t,ot)

PANELS={
    'game_mode':Area(-1.095,-.065,1.04,1.38),
    'match':Area(0,-.065,1.09,1.38),
    'launch':Area(1.095,-.065,1.04,1.38),
}
HEADER=Area(0,.82,3.30,.26)
FOOTER=Area(0,-.91,3.25,.11)


def scale_for_aspect(aspect:float)->float:
    """Keep every card inside the Panda3D aspect2d viewport."""
    if aspect<=0:raise ValueError('Invalid aspect ratio')
    return min(1.0,(aspect-.04)/1.65)


def validate_layout():
    for i,(name,area) in enumerate(PANELS.items()):
        for other_name,other in list(PANELS.items())[i+1:]:
            if area.intersects(other):
                raise ValueError(f'Lobby cards overlap: {name}/{other_name}')
        if area.intersects(HEADER) or area.intersects(FOOTER):
            raise ValueError(f'Lobby panel overlaps header/footer: {name}')
    return True
