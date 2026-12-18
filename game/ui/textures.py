"""Reliable UI image decoding for source and frozen Panda3D games.

Panda's TexturePool may fail to decode a JPEG in some PyInstaller builds even
when the image exists.  Decode via Pillow, then create an in-RAM Panda Texture.
The decoder is isolated here so it can be tested without Panda3D installed.
"""
from __future__ import annotations
from game.ui.language import localized_ui_parts

from functools import lru_cache
from pathlib import Path

from game.core.resources import resource


def decode_ui_image(path: Path) -> tuple[int, int, bytes]:
    """Return width, height and Panda3D-ready, bottom-up BGRA pixel bytes."""
    if not path.is_file():
        raise FileNotFoundError(f'Missing UI image in packaged game: {path}')
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError as exc:
        raise RuntimeError('Pillow is required for dependable UI image loading') from exc
    try:
        with Image.open(path) as source:
            source.load()  # Force decoding now, not after the image file closes.
            rgba = source.convert('RGBA')
            width, height = rgba.size
            if width < 1 or height < 1:
                raise ValueError(f'Invalid image size: {path}: {rgba.size}')
            # Panda3D's RGBA Texture RAM layout uses BGRA, bottom scanline first.
            return width, height, rgba.tobytes('raw', 'BGRA', 0, -1)
    except (OSError, ValueError, UnidentifiedImageError) as exc:
        raise RuntimeError(f'Cannot decode UI image: {path}: {exc}') from exc


def ui_texture(*parts: str):
    """Load UI textures using the active display language."""
    return _ui_texture(*localized_ui_parts(parts))


@lru_cache(maxsize=80)
def _ui_texture(*parts: str):
    """Decode and cache a texture by its actual resource path."""
    from panda3d.core import Texture

    path = Path(resource('assets', *parts))
    width, height, pixels = decode_ui_image(path)
    texture = Texture(path.name)
    texture.setup2dTexture(width, height, Texture.T_unsigned_byte, Texture.F_rgba)
    texture.setRamImage(pixels)
    texture.setMinfilter(Texture.FTLinear)
    texture.setMagfilter(Texture.FTLinear)
    return texture
