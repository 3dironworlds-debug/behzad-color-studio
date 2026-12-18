"""Change Enemy.glb orange-team palette without changing mesh, skin or clips.

Rewrites only the two embedded atlas PNG bufferViews. Requires the single-atlas
GLB produced by tools/atlas_enemy_glb.py; no original large Enemy.glb needed.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from tools.atlas_enemy_glb import make_atlas,MATERIAL_ORDER
from tools.normalize_multi_skin_glb import read_glb,write_glb,GLB_BIN


def recolor(source:Path,target:Path,palette:Path):
    source,target,palette=map(Path,(source,target,palette))
    if source.resolve()==target.resolve():raise ValueError('Use separate source and output GLBs')
    d,chunks=read_glb(source)
    meta=d.get('extras',{}).get('behzad_atlas_conversion',{})
    if meta.get('version')!=2 or len(d['images'])!=2 or len(d['meshes'][0]['primitives'])!=1:
        raise ValueError('Requires Behzad 0.15.5 single-atlas model')
    mats=meta['source_part_pbr']
    if tuple(m['name'] for m in mats)!=MATERIAL_ORDER:raise ValueError('Unexpected material order')
    colors=json.loads(palette.read_text(encoding='utf-8'))['materials']
    if set(colors)!=set(MATERIAL_ORDER):raise ValueError('Palette is missing material names')
    pngs=make_atlas(mats,colors)
    data=next(b for kind,b in chunks if kind==GLB_BIN)
    views=[d['bufferViews'][im['bufferView']] for im in d['images']]
    first_offset=min(v['byteOffset'] for v in views)
    if first_offset<1024 or sorted(v['byteOffset'] for v in views)!=[v['byteOffset'] for v in views]:
        raise ValueError('Unexpected atlas buffer layout')
    binary=bytearray(data[:first_offset])
    for im,png in zip(d['images'],pngs):
        binary.extend(b'\0'*((-len(binary))%4))
        view=d['bufferViews'][im['bufferView']]
        view['byteOffset']=len(binary);view['byteLength']=len(png)
        binary.extend(png)
    binary.extend(b'\0'*((-len(binary))%4))
    d['buffers'][0]['byteLength']=len(binary)
    d['extras']['behzad_atlas_conversion']['palette_updated']=True
    write_glb(d,[(0,b''),(GLB_BIN,bytes(binary))],target)
    return {'source':str(source),'output':str(target),'bytes':target.stat().st_size,'parts':len(mats)}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--palette',type=Path,default=Path(__file__).resolve().parents[1]/'assets/models/robots/enemy_palette.json')
    a=p.parse_args();print(json.dumps(recolor(a.source,a.output,a.palette),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
