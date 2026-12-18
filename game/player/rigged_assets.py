"""Validated, bundled GLB skeletal characters for this game's blue/orange teams.

Version 1 manifests for old BAM/EGG remain supported. Version 2 contains
embedded glTF animation *names*, not separate animation files.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import json
import math
import os
from game.player.glb_info import inspect_glb

ALLOWED_EXTENSIONS={'.bam','.egg','.glb'}
ALLOWED_CLIPS={'idle','run','win','hit','knockback','sprint','victory','defeat'}

class CharacterLoadError(RuntimeError):
    """No invisible switch to the outdated robot when a GLB fails."""
    pass


@dataclass(frozen=True)
class RigBlueprint:
    model: Path
    clips: dict[str,Path | str]
    scale: float
    forward_offset: float
    z_offset: float
    embedded: bool = False
    walk_cadence: float = 1.0
    walk_fade_in: float = 1/9
    walk_fade_out: float = 1/6.5
    hit_fade_in: float = .09
    hit_fade_out: float = .16


def _safe_asset(base:Path,value:str)->Path:
    if not isinstance(value,str) or not value or '\\' in value or ':' in value or value.startswith('/'):
        raise ValueError('Actor asset path must be relative, with forward slashes')
    parts=value.split('/')
    if any(part in ('','.','..') for part in parts):
        raise ValueError('Actor path cannot escape models folder')
    target=base.joinpath(*parts).resolve()
    if not target.is_relative_to(base.resolve()) or target.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError('Invalid model path or unsupported format')
    if not target.is_file():
        raise FileNotFoundError(f'Missing rigged character model: {target}')
    return target


def load_manifest(base:Path,*,filename='manifest.json')->dict[int,RigBlueprint]:
    base=Path(base).resolve()
    manifest=base/filename
    if not manifest.is_file():return {}
    payload=json.loads(manifest.read_text(encoding='utf-8-sig'))
    if not isinstance(payload,dict) or set(payload)!={'version','runners'} or payload['version'] not in (1,2):
        raise ValueError('Rigged model manifest must be version 1 or 2')
    version=payload['version'];runners=payload['runners']
    if not isinstance(runners,dict) or not set(runners).issubset({'blue','orange'}):
        raise ValueError('Rigged manifest allows blue and orange only')
    parsed={}
    for team,record in runners.items():
        if not isinstance(record,dict) or not {'model','clips'}.issubset(record):
            raise ValueError('Each rig requires model and animation clips')
        if not set(record).issubset({'model','clips','scale','forward_offset','z_offset','walk_cadence',
                                     'walk_fade_in','walk_fade_out','hit_fade_in','hit_fade_out'}):
            raise ValueError('Unknown rig settings')
        clips=record['clips']
        if not isinstance(clips,dict) or not {'idle','run'}.issubset(clips) or not set(clips).issubset(ALLOWED_CLIPS):
            raise ValueError('idle/run are mandatory clips')
        model=_safe_asset(base,record['model'])
        embedded=version==2
        if embedded:
            if model.suffix.lower()!='.glb':
                raise ValueError('Version 2 requires embedded .glb animations')
            info=inspect_glb(model)
            if any(not isinstance(name,str) or name not in info.animations for name in clips.values()):
                raise ValueError('Embedded animation not found in GLB: '+str(model))
            clips=dict(clips)
        else:
            if model.suffix.lower()=='.glb':
                raise ValueError('GLB model with embedded animations requires manifest version 2')
            clips={name:_safe_asset(base,value) for name,value in clips.items()}
        scale=record.get('scale',1.);heading=record.get('forward_offset',0.);z=record.get('z_offset',0.);cadence=record.get('walk_cadence',1.)
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in (scale,heading,z,cadence)):
            raise ValueError('Actor transform must be finite numbers')
        if not (.05<=scale<=10 and -360<=heading<=360 and -5<=z<=5 and .65<=cadence<=1.8):
            raise ValueError('Actor transform out of range')
        intervals=[]
        for key,lo,hi,default in (('walk_fade_in',.04,.65,1/9),
                                  ('walk_fade_out',.04,.65,1/6.5),
                                  ('hit_fade_in',.04,.30,.09),
                                  ('hit_fade_out',.04,.40,.16)):
            number=record.get(key,default)
            if type(number) not in (float,int) or not math.isfinite(number) or not lo<=number<=hi:
                raise ValueError('Invalid skeletal transition parameter: '+key)
            intervals.append(float(number))
        parsed[1 if team=='blue' else 2]=RigBlueprint(model,clips,float(scale),float(heading),float(z),embedded,float(cadence),*intervals)
    return parsed


def try_attach_actor(root,team,*,base=None):
    """Return (Actor, mount, blueprint) or None; release Actor with cleanup()."""
    if base is None:
        from game.core.resources import resource
        base=Path(resource('assets','models','robots'))
    actor=None
    mount=None
    try:
        spec=load_manifest(base).get(team)
        if spec is None:
            raise CharacterLoadError(f'No rig manifest entry for player {team}; check manifest.json')
        from direct.actor.Actor import Actor
        from panda3d.core import Filename
        if spec.embedded:
            import gltf  # registers Python GLB loader in Panda's Loader system
            actor=Actor(Filename.fromOsSpecific(str(spec.model)).getFullpath())
            available={str(name) for name in actor.getAnimNames()}
            missing={clip for clip in spec.clips.values() if clip not in available}
            if missing:
                actor.cleanup()
                raise ValueError(f'GLB animations not available in Panda Actor: {sorted(missing)}; got {sorted(available)}')
        else:
            actor=Actor(str(spec.model),{name:str(path) for name,path in spec.clips.items()})
        # Preserve material and texture attributes from GLB, including Enemy's unified colour-atlas material.  Never set a flat color on
        # Actor or mount, as it would multiply/suppress the PBR texture color.
        actor.setBlend(frameBlend=True)
        mount=root.attachNewNode('skinned_character')
        actor.reparentTo(mount)
        actor.setScale(spec.scale)
        actor.setZ(spec.z_offset)
        actor.loop(str(spec.clips['idle']) if spec.embedded else 'idle')
        return actor,mount,spec
    except Exception as exc:
        if actor is not None:
            try:actor.cleanup()
            except Exception:pass
        if mount is not None:mount.removeNode()
        description=(f'Player {team}: failed to initialize required GLB Actor '
                     f'({"Player.glb" if team == 1 else "Enemy.glb"}). '
                     'Verify the normalized single-skin GLB, bundled textures, clips and Panda3D glTF loader; '
                     f'and inspect last_error.log. Cause: {type(exc).__name__}: {exc}')
        # The legacy character is available only for explicitly requested
        # emergency diagnosis. It can NEVER silently appear in a normal game.
        if os.environ.get('BCT_ALLOW_LEGACY_MODELS') == '1':
            print('[BCT] EMERGENCY legacy-character mode:',description)
            return None
        raise CharacterLoadError(description) from exc
