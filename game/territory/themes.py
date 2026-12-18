"""Validated, serializable visual environments for Color Territory only.

This module has no Panda3D dependency, so editor/project files and CI can use it.
"""
from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True)
class VisualTheme:
    key: str
    persian_name: str
    sky: tuple[tuple[float,float,float], ...]  # zenith -> horizon -> lower hemisphere
    ambient: tuple[float,float,float,float]
    sun: tuple[float,float,float,float]
    fill: tuple[float,float,float,float]
    floor: tuple[float,float,float,float]
    trim: tuple[float,float,float,float]
    stone: tuple[float,float,float,float]
    haze: tuple[float,float,float,float]
    accent: tuple[float,float,float,float]

THEMES: dict[str, VisualTheme] = {
    'prism_garden': VisualTheme(
        key='prism_garden', persian_name='باغ کریستالی رنگ‌ها',
        sky=((.07,.19,.30),(.18,.48,.55),(.48,.75,.67),(.43,.65,.75),(.12,.24,.37)),
        ambient=(.53,.62,.64,1),sun=(1.08,.94,.73,1),fill=(.31,.73,.87,1),
        floor=(.18,.40,.48,1),trim=(.14,.94,.77,1),stone=(.14,.27,.36,1),
        haze=(.36,.83,.67,1),accent=(1.,.55,.82,1)),
    'sky_island': VisualTheme(
        key='sky_island', persian_name='جزیرهٔ آسمانی',
        sky=((.095,.075,.29),(.24,.19,.57),(.43,.27,.64),(.23,.50,.73),(.11,.22,.41)),
        ambient=(.43,.48,.68,1),sun=(1.0,.85,.76,1),fill=(.30,.48,.82,1),
        floor=(.26,.34,.52,1),trim=(.17,.79,1,1),stone=(.18,.24,.43,1),
        haze=(.22,.76,1,1),accent=(.91,.57,1,1)),
    'neon_city': VisualTheme(
        key='neon_city', persian_name='شهر نئونی',
        sky=((.018,.013,.095),(.06,.025,.19),(.18,.046,.31),(.26,.075,.38),(.06,.05,.15)),
        ambient=(.33,.35,.61,1),sun=(.73,.42,.95,1),fill=(.21,.61,.90,1),
        floor=(.20,.23,.40,1),trim=(.90,.26,.96,1),stone=(.17,.15,.35,1),
        haze=(.93,.28,.99,1),accent=(.13,.92,1,1)),
}

def get_theme(key: str) -> VisualTheme:
    try:
        return THEMES[key]
    except (KeyError,TypeError) as exc:
        raise ValueError(f'Unknown Color Territory environment: {key!r}. Available: {", ".join(THEMES)}') from exc
