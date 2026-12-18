"""Local couch lobby, map selection and timer preset domain state.

LAN host and guest are started from the UI, while this state selects the
local arena map and timer preset. The host alone starts LAN matches.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from game.core.resources import resource
from game.core.state import ArenaSpec
import json

DURATIONS=(60,120,180,300,600)
from game.ai.opponent import DIFFICULTIES
from game.core.modes import VICTORY_MODES

@dataclass
class LobbySelection:
    maps: tuple[tuple[str,str],...]
    index: int = 0
    duration: int = 180
    mode: str = 'local_two_players'
    ai_difficulty: str = 'normal'
    victory_mode: str = 'timed'

    @classmethod
    def discover(cls, chosen_path: str | Path | None=None):
        if chosen_path:
            provided=Path(chosen_path)
            if not provided.is_file() and provided.name==str(chosen_path):
                provided=Path(resource('levels',provided.name))
            paths=[provided]
        else:
            paths=sorted(Path(resource('levels')).glob('*.json'))
        maps=[]
        for path in paths:
            try:
                data=json.loads(path.read_text(encoding='utf-8-sig'))
                ArenaSpec.from_dict(data)
            except (OSError,ValueError,KeyError,TypeError,json.JSONDecodeError):
                continue
            maps.append((str(path),str(data.get('title',path.stem))))
        if not maps:raise ValueError('No valid maps found for the Color Territory lobby')
        selected=cls(tuple(maps))
        try:selected.victory_mode=ArenaSpec.from_dict(json.loads(Path(maps[0][0]).read_text(encoding='utf-8-sig'))).match_rules.victory_mode
        except (OSError,ValueError,TypeError):pass
        return selected

    @property
    def level_path(self):return self.maps[self.index][0]
    @property
    def level_name(self):return self.maps[self.index][1]

    def set_mode(self, mode: str):
        if mode not in ('local_two_players','solo_ai'):
            raise ValueError('Unknown lobby match mode')
        self.mode=mode

    def cycle_ai_difficulty(self, step=1):
        index=DIFFICULTIES.index(self.ai_difficulty)
        self.ai_difficulty=DIFFICULTIES[(index+int(step))%len(DIFFICULTIES)]

    def cycle_victory(self, step=1):
        index=VICTORY_MODES.index(self.victory_mode)
        self.victory_mode=VICTORY_MODES[(index+int(step))%len(VICTORY_MODES)]

    def cycle(self,offset:int):
        self.index=(self.index+int(offset))%len(self.maps)
        # Selecting a map applies its authored victory-rule preset.
        try:
            data=json.loads(Path(self.level_path).read_text(encoding='utf-8-sig'))
            self.victory_mode=ArenaSpec.from_dict(data).match_rules.victory_mode
        except (OSError,ValueError,TypeError,json.JSONDecodeError):
            self.victory_mode='timed' 

    def adjust_duration(self,step:int):
        at=min(range(len(DURATIONS)),key=lambda i:abs(DURATIONS[i]-self.duration))
        self.duration=DURATIONS[(at+int(step))%len(DURATIONS)]
