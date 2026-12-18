"""GLB 2.0 asset inspection, independent of the renderer.

The importer must not silently discard the user's authored skinning, textures
or named animations. This module verifies their presence before Windows builds.
It never executes data from GLB; only parses the JSON chunk.
"""
from __future__ import annotations
from pathlib import Path
from dataclasses import dataclass
import json
import struct

@dataclass(frozen=True)
class GlbInfo:
    animations: tuple[str,...]
    skins: int
    joints: int
    meshes: int
    materials: int
    images: int
    pbr_materials: int
    unsupported_extensions: tuple[str,...]


def inspect_glb(path: str | Path) -> GlbInfo:
    path=Path(path)
    with path.open('rb') as f:
        header=f.read(20)
        if len(header)!=20:
            raise ValueError('Incomplete GLB header: '+str(path))
        magic,version,total,chunk_size,chunk_kind=struct.unpack('<4sIIII',header)
        if magic!=b'glTF' or version!=2 or total!=path.stat().st_size or chunk_kind!=0x4e4f534a:
            raise ValueError('Invalid GLB 2.0 header: '+str(path))
        if chunk_size<=0 or chunk_size>32_000_000 or chunk_size%4:
            raise ValueError('GLB metadata out of bounds')
        metadata=json.loads(f.read(chunk_size).decode('utf-8'))
    anims=tuple(a.get('name','') for a in metadata.get('animations',[]))
    skins=metadata.get('skins',[])
    joints=sum(len(s.get('joints',[])) for s in skins)
    materials=metadata.get('materials',[])
    pbr=sum('pbrMetallicRoughness' in material for material in materials)
    if not metadata.get('meshes') or not skins or joints<1 or len(anims)!=len(set(anims)) or any(not a for a in anims):
        raise ValueError('A skinned character with distinctly named clips is required: '+str(path))
    return GlbInfo(anims,len(skins),joints,len(metadata.get('meshes',[])),len(materials),
                   len(metadata.get('images',[])),pbr,
                   tuple(metadata.get('extensionsRequired',[])))
