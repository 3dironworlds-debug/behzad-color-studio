"""Game-specific GLB character import and animation-profile authoring.

Character edits change the local project's assets manifest, NOT a level's rules.
Source Player.glb and Enemy.glb never get overwritten.  Import alone does not
activate a model: activation requires an explicit, validated save operation.
"""
from __future__ import annotations

import copy
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import tempfile

from game.player.glb_info import inspect_glb
from game.player.rigged_assets import load_manifest

CLIPS = {
    'idle':'Idle_Subtle','run':'Walk','sprint':'Sprint','hit':'Hit_Chest',
    'knockback':'Hit_Knockback_RM','victory':'Victory','defeat':'Defeat',
}
ORIGINAL_MODELS = {1:'Player.glb', 2:'Enemy.glb'}
TEAM_NAMES = {1:'blue', 2:'orange'}
DEFAULTS = {
    1: {'scale':1.,'forward_offset':180.,'z_offset':0.,'walk_cadence':1.18},
    2: {'scale':.83,'forward_offset':180.,'z_offset':0.,'walk_cadence':1.18},
}
TRANSITIONS = {
    'walk_fade_in':(0.04,0.65,1/9),
    'walk_fade_out':(0.04,0.65,1/6.5),
    'hit_fade_in':(0.04,0.30,.09),
    'hit_fade_out':(0.04,0.40,.16),
}
NUMBERS = {
    'scale':(.05,10.),'forward_offset':(-360.,360.),
    'z_offset':(-5.,5.), 'walk_cadence':(.65,1.8),
    **{key:(range_[0],range_[1]) for key,range_ in TRANSITIONS.items()},
}
MAX_IMPORT_BYTES = 48 * 1024 * 1024


def _check_team(team:int)->str:
    if type(team) is not int or team not in TEAM_NAMES:
        raise ValueError('Choose the blue or orange team')
    return TEAM_NAMES[team]


def validate_glb(path:Path)->dict:
    """Reject unsupported/externally linked GLB before it enters the project.

    Structural checks are not a substitute for a LIVE Panda3D Actor/GPU test.
    """
    path=Path(path)
    if not path.is_file() or path.suffix.lower()!='.glb' or not 128<=path.stat().st_size<=MAX_IMPORT_BYTES:
        raise ValueError('Import a GLB 2.0 file (maximum 48 MiB)')
    info=inspect_glb(path)
    if info.meshes!=1 or info.skins!=1 or info.joints<1:
        raise ValueError('This Panda3D project requires one skinned mesh and one skin')
    if info.pbr_materials<1 or info.images<1 or info.materials<1:
        raise ValueError('Character needs embedded textures and PBR materials')
    if info.unsupported_extensions:
        raise ValueError('Unsupported mandatory glTF extensions: '+', '.join(info.unsupported_extensions))
    missing=set(CLIPS.values())-set(info.animations)
    if missing:
        raise ValueError('Missing required authored skeletal clips: '+', '.join(sorted(missing)))
    with path.open('rb') as source:
        header=source.read(20)
        _,_,_,length,_=struct.unpack('<4sIIII',header)
        document=json.loads(source.read(length).decode('utf-8'))
    if any(img.get('uri') or 'bufferView' not in img for img in document.get('images',[])):
        raise ValueError('Images must be embedded in the GLB, not external files')
    if any(buf.get('uri') for buf in document.get('buffers',[])):
        raise ValueError('External model buffers are not supported')
    joints=set(document['skins'][0].get('joints',[]))
    if not joints:
        raise ValueError('Character has no skinned joints')
    for role,name in CLIPS.items():
        animation=next(a for a in document['animations'] if a.get('name')==name)
        if not animation.get('channels') or not animation.get('samplers'):
            raise ValueError('Empty skeletal animation: '+name)
        targets={ch.get('target',{}).get('node') for ch in animation['channels']}
        if not targets.intersection(joints):
            raise ValueError('Animation does not target skeleton joints: '+name)
    return {'file':path.name,'size':path.stat().st_size,'skins':info.skins,
            'joints':info.joints,'materials':info.materials,'embedded_images':info.images,
            'animations':list(info.animations), 'sha256':sha256(path.read_bytes()).hexdigest()}


def imported_models(base:Path)->tuple[Path,...]:
    library=Path(base)/'custom'
    return tuple(sorted((p for p in library.glob('*.glb') if p.is_file()), key=lambda p:p.name.lower()))


def import_glb(base:Path, source:Path)->Path:
    """Copy a validated candidate to a uniquely named local library asset.

    Existing original GLBs and active manifest are never touched by import.
    """
    base=Path(base).resolve()
    source=Path(source).resolve(strict=True)
    details=validate_glb(source)
    readable=re.sub(r'[^A-Za-z0-9_-]+','_',source.stem)[:36].strip('_') or 'actor'
    filename=f'{readable}_{details["sha256"][:14]}.glb'
    directory=base/'custom'
    directory.mkdir(parents=True,exist_ok=True)
    destination=directory/filename
    if destination.exists():
        if sha256(destination.read_bytes()).hexdigest()!=details['sha256']:
            raise ValueError('Existing import filename has different contents')
        return destination
    fd,temporary=tempfile.mkstemp(prefix='.character_',suffix='.glb',dir=directory)
    try:
        with os.fdopen(fd,'wb') as out,source.open('rb') as inp:
            shutil.copyfileobj(inp,out,1024*1024)
            out.flush();os.fsync(out.fileno())
        validate_glb(Path(temporary))
        if sha256(Path(temporary).read_bytes()).hexdigest()!=details['sha256']:
            raise ValueError('Imported GLB changed during copy')
        os.replace(temporary,destination)
    finally:
        if os.path.exists(temporary):os.unlink(temporary)
    return destination


def _float_setting(key,value)->float:
    if key not in NUMBERS or type(value) not in (int,float) or not math.isfinite(value):
        raise ValueError(f'Invalid character setting: {key}')
    lo,hi=NUMBERS[key]
    if not lo<=value<=hi:
        raise ValueError(f'{key}: choose a value from {lo} to {hi}')
    return float(value)


def read_character(base:Path,team:int)->tuple[dict,dict]:
    team_name=_check_team(team)
    base=Path(base)
    payload=json.loads((base/'manifest.json').read_text(encoding='utf-8'))
    # Validation ensures a missing or broken model is never shown as an active character.
    load_manifest(base)
    record=copy.deepcopy(payload['runners'][team_name])
    for name,(_lo,_hi,default) in TRANSITIONS.items():
        record.setdefault(name,default)
    return record,validate_glb(base/record['model'])


def save_character(base:Path,team:int,*,model:str,settings:dict)->None:
    """Atomically update only one team; validate everything before commit.

    A stable previous-manifest copy allows recovery if an external tool breaks
    the active manifest. Editing preserves the other player's settings.
    """
    team_name=_check_team(team)
    base=Path(base).resolve()
    if not isinstance(model,str) or '\\' in model or ':' in model or model.startswith('/') or any(p in ('','.','..') for p in model.split('/')):
        raise ValueError('Model must be a safe relative path below robots')
    target=(base/model).resolve()
    if not target.is_relative_to(base) or target.suffix.lower()!='.glb' or not target.is_file():
        raise ValueError('Choose a bundled GLB file')
    if model != ORIGINAL_MODELS[team] and not model.startswith('custom/'):
        raise ValueError('Custom characters must be imported into the local GLB library')
    validate_glb(target)
    if not isinstance(settings,dict) or set(settings)!=set(NUMBERS):
        raise ValueError('All character and transition settings are required')
    clean={name:_float_setting(name,value) for name,value in settings.items()}
    manifest=base/'manifest.json'
    original=manifest.read_bytes()
    payload=json.loads(original.decode('utf-8-sig'))
    if payload.get('version')!=2 or not isinstance(payload.get('runners'),dict) or team_name not in payload['runners']:
        raise ValueError('Active character manifest format is not supported')
    record=payload['runners'][team_name]
    record.update({'model':model,'clips':dict(CLIPS),**clean})
    # Complete validation is performed against an isolated sibling manifest.
    serialized=(json.dumps(payload,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    fd,temporary=tempfile.mkstemp(prefix='.manifest_',suffix='.json',dir=base)
    try:
        with os.fdopen(fd,'wb') as out:
            out.write(serialized);out.flush();os.fsync(out.fileno())
        load_manifest(base,filename=Path(temporary).name)
        # Do not lose the previous valid manifest on Windows if a save fails.
        (base/'manifest.previous.json').write_bytes(original)
        os.replace(temporary,manifest)
    finally:
        if os.path.exists(temporary):os.unlink(temporary)


def reset_character(base:Path,team:int)->None:
    _check_team(team)
    settings={**DEFAULTS[team], **{key:v[2] for key,v in TRANSITIONS.items()}}
    save_character(base,team,model=ORIGINAL_MODELS[team],settings=settings)
