"""Panda3D 1.10 metallic/roughness material profiles with safe legacy fallback.

These are *PBR input properties*, not a promise that the entire frame uses a
fully calibrated PBR shader. The ocean has its own GLSL shader and balanced
quality keeps a conventional fixed-pipeline appearance.
"""
from __future__ import annotations
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class MetalRoughProfile:
    metallic: float
    roughness: float
    shininess: float
    specular: tuple[float,float,float,float]

    def __post_init__(self):
        values=(self.metallic,self.roughness,self.shininess,*self.specular)
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in values):
            raise ValueError('Material inputs must be finite')
        if not (0<=self.metallic<=1 and .04<=self.roughness<=1 and 1<=self.shininess<=128):
            raise ValueError('Invalid metallic/roughness values')
        if len(self.specular)!=4 or any(not 0<=v<=1 for v in self.specular):
            raise ValueError('Invalid specular tint')


PROFILES={
    'ceramic':MetalRoughProfile(.10,.22,86,(.85,.92,1.,1.)),
    'visor':MetalRoughProfile(.38,.12,112,(.64,.94,1.,1.)),
    'deck':MetalRoughProfile(.58,.29,78,(.78,.90,1.,1.)),
}


def configure_material(material, profile, quality):
    """Apply safely without requiring a separate renderer package.

    On Panda3D 1.10, Material has the Metalness workflow. Shader support is
    driver- and renderer-specific, so the classic specular path remains set.
    """
    if quality not in ('balanced','high'):raise ValueError('Unknown quality')
    if profile not in PROFILES:raise ValueError('Unknown material profile')
    p=PROFILES[profile]
    material.setShininess(p.shininess)
    material.setSpecular(p.specular)
    if quality=='high' and hasattr(material,'setMetallic') and hasattr(material,'setRoughness'):
        material.setMetallic(p.metallic)
        material.setRoughness(p.roughness)
    return material
