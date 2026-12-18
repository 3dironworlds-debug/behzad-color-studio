"""glTF material shading for both graphics tiers of Behzad Color Territory.

The supplied characters rely on PBR base-color, normal, metal and roughness.
Disabling simplepbr for Balanced made them nearly black on Windows.  Do not
replace the character material with a flat tint or disable its textures.
High/ Balanced shadows remain selected separately by the arena light budget.
"""
from __future__ import annotations


class PbrInitializationError(RuntimeError):
    """A required renderer could not start; don't silently publish black actors."""


def pbr_options(quality):
    if quality not in ('balanced','high'):
        raise ValueError('Invalid graphics quality')
    # Enable the PBR shader for BOTH levels. In Balanced the light source does
    # not cast a shadow map, so there is no extra shadow-map pass in that tier.
    # Keeping enable_shadows on allows switching to High in the lobby without
    # tearing down/reinitializing the entire global render pipeline.
    return dict(enable_shadows=True,max_lights=6,
                use_normal_maps=True,use_emission_maps=True,
                use_occlusion_maps=True)


def install_pbr(base, quality):
    options=pbr_options(quality)
    try:
        import simplepbr
        pipeline=simplepbr.init(**options)
    except (ImportError,ValueError,RuntimeError,AttributeError,TypeError,OSError) as exc:
        raise PbrInitializationError(
            'GLB characters require panda3d-simplepbr (including Balanced graphics). '
            'The PBR renderer could not start; check Panda3D, GPU driver, and '
            f'last_error.log. Cause: {type(exc).__name__}: {exc}') from exc
    if pipeline is None:
        raise PbrInitializationError('simplepbr.init returned no renderer; characters would appear unlit')
    return pipeline
