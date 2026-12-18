"""Validated, backwards-compatible victory and survival rules for Color Territory.

This module deliberately has no Panda3D dependencies. The host applies these
rules; LAN guests display the authoritative snapshot instead of simulating RNG.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from math import isfinite

VICTORY_MODES = ('timed', 'territory', 'score', 'survival')
MODE_LABELS = {
    'timed': 'مسابقه زمان‌دار',
    'territory': 'تصرف درصد مشخص',
    'score': 'رسیدن به امتیاز هدف',
    'survival': 'بقا در طوفان رنگی',
}

@dataclass(frozen=True)
class MatchRules:
    victory_mode: str = 'timed'
    territory_percent: int = 65
    score_target: int = 75
    survival_wave_period: float = 9.0
    survival_intensity: int = 3
    survival_seed: int = 9714

    def validate(self):
        if self.victory_mode not in VICTORY_MODES:
            raise ValueError('Unknown victory mode')
        if type(self.territory_percent) is not int or not 35 <= self.territory_percent <= 95:
            raise ValueError('Territory target must be 35..95 percent')
        if type(self.score_target) is not int or not 3 <= self.score_target <= 3200:
            raise ValueError('Score target must be 3..3200')
        if type(self.survival_wave_period) not in (int, float) or not isfinite(self.survival_wave_period) or not 3 <= self.survival_wave_period <= 45:
            raise ValueError('Wave period must be a finite number between 3 and 45')
        if type(self.survival_intensity) is not int or not 1 <= self.survival_intensity <= 7:
            raise ValueError('Wave intensity must be an integer between 1 and 7')
        if type(self.survival_seed) is not int or not 0 <= self.survival_seed <= 2147483647:
            raise ValueError('Survival seed must be an unsigned 31-bit integer')
        return True

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, raw=None):
        if raw is None:raw = {}
        if not isinstance(raw, dict) or set(raw)-set(cls.__dataclass_fields__):
            raise ValueError('Invalid match rules or unknown rule')
        value=cls(**raw)
        value.validate()
        return value

    def description(self):
        if self.victory_mode == 'territory':
            return f'TERRITORY {self.territory_percent}%'
        if self.victory_mode == 'score':
            return f'FIRST TO {self.score_target} POINTS'
        if self.victory_mode == 'survival':
            return f'SURVIVAL - STORM EVERY {self.survival_wave_period:g}s'
        return 'TIMED - MOST TERRITORY WINS'
