"""Optional map-authored materials on procedural scenery only; no actor changes.

Fixed-function friendly; Panda3D high-quality mode also receives metal/rough
material inputs when supported. Never installs or overwrites the ocean shader.
"""
from __future__ import annotations
from panda3d.core import Material, TransparencyAttrib, Texture
from game.core.resources import resource
from game.territory.material_settings import rgb, TEXTURES


def apply_material(node, style, quality, loader, texture_cache=None):
    """Apply a validated MaterialStyle to a NodePath and return the material."""
    if quality not in ('balanced','high'):raise ValueError('Unknown graphics quality')
    material=Material()
    # Approximate classic specular from roughness on balanced displays.
    material.setShininess(max(3.,min(128.,4.+124.*(1.-style.roughness)**2)))
    brightness=.22+.75*(1.-style.roughness)
    material.setSpecular((brightness,brightness,brightness,1.))
    if quality=='high' and hasattr(material,'setMetallic') and hasattr(material,'setRoughness'):
        material.setMetallic(style.metallic)
        material.setRoughness(style.roughness)
    if style.glow>0 or style.shader=='emissive':
        strength=max(style.glow,.18 if style.shader=='emissive' else 0.)
        material.setEmission((*tuple(min(1.,p*strength) for p in rgb(style.glow_color)),1.))
    node.setMaterial(material,1)
    node.setColorScale(*rgb(style.tint),style.opacity)
    if style.opacity<.999:
        node.setTransparency(TransparencyAttrib.MAlpha,1)
    if style.shader=='unlit':
        node.setLightOff(1)
    if style.texture!='none':
        if style.texture not in TEXTURES:raise ValueError('Unknown texture')
        cache=texture_cache if texture_cache is not None else {}
        texture=cache.get(style.texture)
        if texture is None:
            texture=loader.loadTexture(resource('assets','textures','materials',style.texture+'.png'))
            if texture is None:
                raise RuntimeError('Bundled material texture is missing: '+style.texture)
            texture.setWrapU(Texture.WMRepeat)
            texture.setWrapV(Texture.WMRepeat)
            cache[style.texture]=texture
        node.setTexture(texture,1)
    return material
