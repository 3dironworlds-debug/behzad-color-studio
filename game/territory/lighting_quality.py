"""Bounded light/shadow budgets for this dedicated two-player arena.

These numbers describe configured renderer resources, not measured GPU frame rate.
The high tier uses a tightly fitted shadow frustum; balanced preserves the
legacy inexpensive lighting path. All helpers are deterministic and pure.
"""
from __future__ import annotations
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class ShadowBudget:
    enabled: bool
    map_size: int
    film_width: float
    film_height: float
    near: float = 1.0
    far: float = 110.0


def shadow_budget(quality: str, width: int, height: int, tile_size: float) -> ShadowBudget:
    if quality not in ('balanced', 'high'):
        raise ValueError('Unknown graphics quality')
    if type(width) is not int or type(height) is not int or not 4 <= width <= 80 or not 4 <= height <= 80:
        raise ValueError('Invalid arena dimensions')
    if not isinstance(tile_size,(float,int)) or not math.isfinite(tile_size) or not .5 <= tile_size <= 5:
        raise ValueError('Invalid tile size')
    # Fit the rectangle, not a square based on its longest dimension: a
    # tighter orthographic frustum spends texels on the characters/props.
    w=max(20.0, width * tile_size * 1.45 + 12.0)
    h=max(20.0, height * tile_size * 1.45 + 12.0)
    return ShadowBudget(quality=='high', 2048 if quality=='high' else 0, w, h)
