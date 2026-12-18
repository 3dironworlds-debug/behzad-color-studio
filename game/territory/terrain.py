"""Bounded, deterministic decorative terrain surrounding Color Territory's arena.

Only the four-cell-wide *exterior* ring can be sculpted.  The playable tiles,
spawn positions, physics and capture/score simulation are never heightmapped.
This module deliberately has no Panda3D or GUI dependency.
"""
from __future__ import annotations
from dataclasses import dataclass
from math import hypot, isfinite

BORDER = 4
MIN_HEIGHT, MAX_HEIGHT = -1.25, 3.8
SURFACES = ('grass', 'rock', 'sand', 'road', 'water')
SURFACE_COLORS = {
    'grass': '#518d64', 'rock': '#87919b', 'sand': '#d4b47a',
    'road': '#5c6475', 'water': '#168bc2',
}
HEIGHT_TOOLS = ('raise', 'lower', 'smooth', 'flatten', 'reset')
ALL_TOOLS = HEIGHT_TOOLS + SURFACES


def exterior_cell(x: int, y: int, width: int, height: int) -> bool:
    """The ring is indexed in tile units; x/y within the board are forbidden."""
    return (type(x) is int and type(y) is int and
            -BORDER <= x < width + BORDER and
            -BORDER <= y < height + BORDER and
            not (0 <= x < width and 0 <= y < height))


def near_arena(x: int, y: int, width: int, height: int) -> bool:
    return (-1 <= x <= width and -1 <= y <= height)


@dataclass(frozen=True)
class TerrainCell:
    x: int
    y: int
    height: float = 0.0
    surface: str = 'grass'

    @classmethod
    def from_dict(cls, data, width, height):
        if not isinstance(data, dict) or set(data) != {'x', 'y', 'height', 'surface'}:
            raise ValueError('Invalid terrain cell structure')
        x, y = data['x'], data['y']
        if not exterior_cell(x, y, width, height):
            raise ValueError('Terrain cannot overlap playable tiles or leave exterior ring')
        height_value = data['height']
        if type(height_value) not in (float, int) or not isfinite(height_value):
            raise ValueError('Terrain height must be finite and numeric')
        height_value = float(height_value)
        if not MIN_HEIGHT <= height_value <= MAX_HEIGHT:
            raise ValueError('Terrain height is outside safe bounds')
        if near_arena(x, y, width, height) and height_value > .4:
            raise ValueError('Terrain near the arena cannot obscure its edge')
        surface = data['surface']
        if type(surface) is not str or surface not in SURFACES:
            raise ValueError('Unknown terrain surface')
        return cls(x, y, height_value, surface)

    def to_dict(self):
        return {'x': self.x, 'y': self.y, 'height': self.height, 'surface': self.surface}


@dataclass(frozen=True)
class TerrainSettings:
    enabled: bool = False
    cells: tuple[TerrainCell, ...] = ()

    @classmethod
    def from_dict(cls, data, width, height):
        if data is None:
            return cls()
        if not isinstance(data, dict) or set(data) != {'enabled', 'cells'}:
            raise ValueError('Invalid terrain settings')
        if type(data['enabled']) is not bool or not isinstance(data['cells'], list):
            raise ValueError('Invalid terrain flag/cells')
        max_cells = (width + 2 * BORDER) * (height + 2 * BORDER) - width * height
        if len(data['cells']) > max_cells:
            raise ValueError('Terrain cell limit exceeded')
        cells = tuple(TerrainCell.from_dict(c, width, height) for c in data['cells'])
        if len({(c.x, c.y) for c in cells}) != len(cells):
            raise ValueError('Duplicate terrain cell')
        return cls(data['enabled'], cells)

    def to_dict(self):
        return {'enabled': self.enabled, 'cells': [c.to_dict() for c in self.cells]}

    def lookup(self):
        return {(c.x, c.y): c for c in self.cells}


def sculpt(settings: TerrainSettings, width: int, height: int, x: int, y: int,
           tool: str, *, radius: int = 1, strength: float = .65) -> TerrainSettings:
    """Produce one undoable brush stroke; never change gameplay cells.

    Sampling for smooth uses the *old* grid, so drag order doesn't change a
    single stroke's result.  Sparse entries are cleared when fully default.
    """
    if not exterior_cell(x, y, width, height):
        raise ValueError('Terrain brush requires an exterior terrain cell')
    if tool not in ALL_TOOLS:
        raise ValueError('Unknown terrain brush')
    if type(radius) is not int or not 0 <= radius <= 3:
        raise ValueError('Terrain radius must be 0–3')
    if type(strength) not in (float, int) or not isfinite(strength) or not .05 <= strength <= 1.5:
        raise ValueError('Terrain strength must be finite and 0.05–1.5')
    old = settings.lookup()
    updated = dict(old)
    for cy in range(y-radius, y+radius+1):
        for cx in range(x-radius, x+radius+1):
            if not exterior_cell(cx, cy, width, height):
                continue
            dist = hypot(cx-x, cy-y)
            if dist > radius + .001:
                continue
            falloff = 1. if radius == 0 else max(.0, 1.-dist/(radius+.65))
            current = old.get((cx, cy), TerrainCell(cx, cy))
            z, surface = current.height, current.surface
            if tool == 'raise':
                z += strength * falloff
            elif tool == 'lower':
                z -= strength * falloff
            elif tool == 'smooth':
                nearby = [old.get((nx,ny), TerrainCell(nx,ny)).height
                          for nx,ny in ((cx-1,cy),(cx+1,cy),(cx,cy-1),(cx,cy+1),(cx,cy))
                          if exterior_cell(nx,ny,width,height)]
                z += (sum(nearby)/len(nearby)-z) * min(1.,strength*falloff)
            elif tool == 'flatten':
                z += (0.-z) * min(1.,strength*falloff)
            elif tool == 'reset':
                z += (0.-z) * min(1.,strength*falloff)
                if strength * falloff >= .999:surface='grass'
            else:
                surface=tool
                if tool == 'water':z=min(z,-.45)
            top=.4 if near_arena(cx,cy,width,height) else MAX_HEIGHT
            z = round(max(MIN_HEIGHT,min(top,z)),3)
            next_cell=TerrainCell(cx,cy,z,surface)
            if z == 0. and surface == 'grass':updated.pop((cx,cy),None)
            else:updated[(cx,cy)]=next_cell
    return TerrainSettings(enabled=True,cells=tuple(updated[k] for k in sorted(updated)))


def terrain_world_cell(world_x: float, world_y: float, width: int,
                       height: int, tile_size: float):
    """World-to-grid picking; returns None on gameplay area or exterior beyond ring."""
    from math import floor
    if not all(isfinite(v) for v in (world_x, world_y, tile_size)) or tile_size <= 0:
        return None
    x = floor(world_x/tile_size + width/2)
    y = floor(world_y/tile_size + height/2)
    return (x,y) if exterior_cell(x,y,width,height) else None


def resize_terrain(raw, old_width: int, old_height: int, width: int, height: int):
    """Keep cells that are valid for new bounds; never turn old terrain into gameplay."""
    prior = TerrainSettings.from_dict(raw, old_width, old_height)
    return TerrainSettings(prior.enabled, tuple(c for c in prior.cells
                           if exterior_cell(c.x,c.y,width,height) and
                           (not near_arena(c.x,c.y,width,height) or c.height <= .4))).to_dict()
