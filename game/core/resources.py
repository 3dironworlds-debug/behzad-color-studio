"""Runtime-safe path handling for source checkout and PyInstaller bundle."""
from __future__ import annotations
from pathlib import Path
import json
import sys

def root() -> Path:
    return Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parents[2]))

def resource(*parts:str) -> str:
    return str(root().joinpath(*parts))

def read_level(filename:str='island01.json'):
    from game.core.state import ArenaSpec
    path=Path(filename)
    if not path.is_file():
        path=Path(resource('levels',filename))
    return ArenaSpec.from_dict(json.loads(path.read_text(encoding='utf-8')))

def read_config()->dict:
    return json.loads(Path(resource('config','game.json')).read_text(encoding='utf-8'))
