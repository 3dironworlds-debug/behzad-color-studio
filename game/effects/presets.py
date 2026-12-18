"""Renderer-independent particle budgets and explosion presets.

All effects in the game consume these data contracts. Bounds make effects
predictable on weaker machines, important for future LAN synchronization.
"""
from __future__ import annotations
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class FXBudget:
    sprites: int = 200
    shocks: int = 22
    claim_count: int = 14
    explosion_count: int = 42
    fountains: bool = True


def fx_budget(quality: str) -> FXBudget:
    return FXBudget(330, 30, 20, 65, True) if quality.lower()=='high' else FXBudget()


def particle_velocity(angle: float, speed: float, vertical: float) -> tuple[float,float,float]:
    if not all(math.isfinite(v) for v in (angle,speed,vertical)) or speed<0:
        raise ValueError('Invalid particle velocity')
    return (math.cos(angle)*speed, math.sin(angle)*speed, vertical)


def fade(age: float, lifetime: float) -> float:
    if lifetime<=0:raise ValueError('Particle lifetime must be positive')
    u=max(0,min(1,age/lifetime))
    return (1-u)*(1-u)
