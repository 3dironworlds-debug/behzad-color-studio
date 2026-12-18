"""Interactive arena tiles used by the game, LAN and dedicated level editor.

All effects are applied by Match, not by a renderer, so the host remains
 authoritative and replay/score tests do not require graphics drivers.
"""
from __future__ import annotations

INTERACTIVE_KINDS = ('speed_pad', 'paint_fountain')
INTERACTIVE_COOLDOWNS = {'speed_pad': 5.0, 'paint_fountain': 8.0}
SPEED_PAD_DURATION = 2.7


def valid_interactive_cells(cells, width, height, blocked, spawns, decorations=(), bonuses=()):
    """Normalize and strictly validate JSON entries; never allow hidden walls."""
    if not isinstance(cells, (tuple, list)) or len(cells) > 48:
        raise ValueError('Interactive tiles must be a list with at most 48 entries')
    used = set(blocked) | set(spawns) | set(decorations) | set(bonuses)
    seen = set()
    result = []
    for entry in cells:
        if not isinstance(entry, (tuple, list)) or len(entry) != 3:
            raise ValueError('Interactive tile must have x, y and kind')
        x, y, kind = entry
        if type(x) is not int or type(y) is not int or kind not in INTERACTIVE_KINDS:
            raise ValueError('Invalid interactive tile coordinates or kind')
        cell = (x, y)
        if not (0 <= x < width and 0 <= y < height) or cell in used or cell in seen:
            raise ValueError('Interactive tile is overlapping, duplicated or outside arena')
        seen.add(cell)
        result.append((x, y, kind))
    return tuple(result)
