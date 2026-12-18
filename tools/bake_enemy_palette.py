"""Bake legible team colors into base-color textures of an animated GLB.

Many parts of the authored Enemy.glb use a glTF baseColorFactor and NO
baseColorTexture; unlike Player.glb, most of its surfaces are untextured.
This conversion bakes a legible, configurable sRGB color into a tiny embedded
PNG for each such primitive, giving the GLB/PBR shader an explicit texture
stage. It does NOT re-mesh, reskin, re-UV, or rewrite animation buffers.

Generate a variant from the normalized Enemy.glb (0.15.4) and palette JSON.
CLI: python tools/bake_enemy_palette.py INPUT.glb OUTPUT.glb [--palette palette.json]

The INPUT must be an unbaked, single-mesh, single-skin file. Never overwrite
in-place. The original material properties are stored in the GLB extras to
support future palette revision, without bundling a second 6MB model.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
from PIL import Image
from tools.normalize_multi_skin_glb import read_glb, GLB_BIN, GLB_JSON, write_glb


def decode_hex(s: str) -> tuple[int,int,int]:
    if not isinstance(s,str) or len(s)!=7 or not s.startswith('#'):
        raise ValueError(f'Expected #RRGGBB hex color: {s!r}')
    try:
        result=tuple(int(s[i:i+2],16) for i in (1,3,5))
    except ValueError as exc:
        raise ValueError(f'Invalid hex color: {s!r}') from exc
    return result


def png_pixel(rgb):
    buf=BytesIO()
    # 2x2 avoids interpolation artefacts on GLB loaders that prefer powers of 2.
    Image.new('RGB',(2,2),rgb).save(buf,format='PNG',optimize=True)
    return buf.getvalue()


def bake(source: Path, dest: Path, palette: Path):
    if source.resolve()==dest.resolve():
        raise ValueError('Input/output must differ (preserve the original GLB)')
    doc,chunks=read_glb(source)
    entries=json.loads(palette.read_text(encoding='utf-8'))
    if not isinstance(entries,dict) or set(entries)!={'version','materials'} or entries['version']!=1:
        raise ValueError('Invalid palette JSON')
    # Re-coloring the delivered GLB is supported: recover only the original
    # binary prefix and metadata entries, then bake a new compact variant.
    previous=doc.get('extras',{}).get('behzad_surface_repair')
    if previous:
        n=previous['baked_materials']
        original_len=previous['unchanged_bin_prefix_bytes']
        if n!=21 or original_len<1024:
            raise ValueError('Unsupported embedded palette version')
        previous_images=previous['previous_images']
        binary_old=next(b for kind,b in chunks if kind==GLB_BIN)
        if original_len>len(binary_old):
            raise ValueError('Original buffer data is missing')
        for mat in doc['materials']:
            if 'behzad_baked_srgb_hex' in mat.get('extras',{}):
                pbr=mat['pbrMetallicRoughness']
                pbr.pop('baseColorTexture')
                pbr['baseColorFactor']=mat['extras'].pop('behzad_original_baseColorFactor')
                mat['extras'].pop('behzad_baked_srgb_hex')
        doc['images']=doc['images'][:previous_images]
        doc['textures']=doc['textures'][:-n]
        doc['bufferViews']=doc['bufferViews'][:-n]
        doc['samplers']=doc['samplers'][:-1]
        doc['buffers'][0]['byteLength']=original_len
        doc['extras'].pop('behzad_surface_repair')
        chunks=[(kind,binary_old[:original_len] if kind==GLB_BIN else data)
                for kind,data in chunks]
    if len(doc.get('skins',[]))!=1 or len(doc.get('meshes',[]))!=1:
        raise ValueError('Requires normalized Enemy.glb (one mesh, one skin)')
    mats=doc['materials']
    if len(mats)!=22 or len(doc['meshes'][0]['primitives'])!=22:
        raise ValueError('Unexpected Enemy mesh/material layout')
    if set(entries['materials'])!={m['name'] for m in mats if 'baseColorTexture' not in m.get('pbrMetallicRoughness',{})}:
        raise ValueError('Palette must name exactly every previously untextured material')
    # The only original GLB binary chunk stays byte-for-byte unchanged at the
    # start of the updated buffer. Append compact embedded PNGs to the end.
    binary=next(b for kind,b in chunks if kind==GLB_BIN)
    original_binary=binary
    views=doc.setdefault('bufferViews',[])
    images=doc.setdefault('images',[])
    textures=doc.setdefault('textures',[])
    samplers=doc.setdefault('samplers',[])
    sampler_index=len(samplers)
    samplers.append({'magFilter':9729,'minFilter':9729,'wrapS':33071,'wrapT':33071})
    written=[]
    for mat in mats:
        pbr=mat['pbrMetallicRoughness']
        if 'baseColorTexture' in pbr:
            continue  # Preserve genuinely textured parts such as shoe soles.
        name=mat['name']
        color=decode_hex(entries['materials'][name])
        if 'TEXCOORD_0' not in doc['meshes'][0]['primitives'][mats.index(mat)]['attributes']:
            raise ValueError(f'{name}: missing UV0 for newly assigned texture')
        mat.setdefault('extras',{})['behzad_original_baseColorFactor']=pbr.get('baseColorFactor',[1,1,1,1])
        mat['extras']['behzad_baked_srgb_hex']=entries['materials'][name]
        png=png_pixel(color)
        pad=(-len(binary))%4
        binary+=b'\x00'*pad
        offset=len(binary)
        binary+=png
        views.append({'buffer':0,'byteOffset':offset,'byteLength':len(png)})
        images.append({'name':f'BCT_{name}_color','mimeType':'image/png','bufferView':len(views)-1})
        textures.append({'name':f'BCT_{name}_color','sampler':sampler_index,'source':len(images)-1})
        pbr['baseColorTexture']={'index':len(textures)-1,'texCoord':0}
        # Material factor is multiplied with the texture; reset it to white so
        # the baked sRGB color appears as authored, not darkened twice.
        pbr['baseColorFactor']=[1.,1.,1.,1.]
        written.append(name)
    doc['buffers'][0]['byteLength']=len(binary)
    binary+=b'\x00'*((-len(binary))%4)
    doc.setdefault('extras',{})['behzad_surface_repair']={
        'version':1,'palette':'color-readable-orange','baked_materials':len(written),
        'previous_images':len(images)-len(written),'unchanged_bin_prefix_bytes':len(original_binary),
        'model_parts_preserved':22,'animation_names':[a['name'] for a in doc.get('animations',[])]}
    updated=[(kind,binary if kind==GLB_BIN else data) for kind,data in chunks]
    write_glb(doc,updated,dest)
    check,new_chunks=read_glb(dest)
    new_binary=next(b for kind,b in new_chunks if kind==GLB_BIN)
    assert new_binary[:len(original_binary)]==original_binary
    assert doc['skins']==check['skins'] and doc['animations']==check['animations']
    assert [p['material'] for p in doc['meshes'][0]['primitives']]==[p['material'] for p in check['meshes'][0]['primitives']]
    assert len(written)==21 and len(check['images'])==25
    return {'model':str(dest),'baked_materials':written,'embedded_images':len(check['images']),
            'original_animation_clips':[a['name'] for a in check['animations']],
            'original_bin_bytes_preserved':len(original_binary)}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--palette',type=Path,default=Path(__file__).resolve().parents[1]/'assets/models/robots/enemy_palette.json')
    args=parser.parse_args()
    print(json.dumps(bake(args.source,args.output,args.palette),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
