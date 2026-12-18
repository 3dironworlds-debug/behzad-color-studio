"""Convert Enemy's 22 independently coloured glTF primitives to ONE atlas-textured
skinned primitive, following the single-textured primitive structure that already
renders correctly for Player.glb.  Do not change skeletal nodes or animations.

The original glTF has seven redundant UV and vertex-color streams per piece;
these are deliberately dropped. All 22 parts' triangles are copied into one
vertex/index stream with one base-color texture and one ORM texture.

Use: python -m tools.atlas_enemy_glb INPUT.glb OUTPUT.glb
Use tools/recolor_enemy_atlas.py to recolour an already-delivered atlas GLB.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
from io import BytesIO
import hashlib
import json
import math
from pathlib import Path
import struct
import numpy as np
from PIL import Image,ImageDraw
from tools.normalize_multi_skin_glb import GLB_BIN,read_glb,write_glb
from tools.bake_enemy_palette import decode_hex

COMPONENT={5121:np.dtype('<u1'),5123:np.dtype('<u2'),5125:np.dtype('<u4'),5126:np.dtype('<f4'),5120:np.dtype('<i1'),5122:np.dtype('<i2')}
WIDTH={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}
MATERIAL_ORDER=('jay.chain','jay.hair_mesh','jay.shoes_main','jay.shoes_laces',
    'jay.shoes_black','DefaultMaterial','jay.shoes_sole_side','jay.shoes_sole',
    'jay.shades_red','jay.shades_grey','jay.shades_black','jay.skin','jay.head',
    'jay.inner_mouth','jay.jacket_main','jay.jacket_rim','jay.jacket_black',
    'jay.jacket_zipper','jay.jacket_zipper_handle','jay.shorts_red',
    'jay.shorts_white','jay.hat')


def read_array(doc,binary,index):
    a=doc['accessors'][index]
    if a.get('sparse') or a.get('bufferView') is None:raise ValueError('Sparse/virtual glTF accessors are unsupported')
    view=doc['bufferViews'][a['bufferView']]
    if view.get('buffer',0)!=0:raise ValueError('Only GLB BIN buffer 0 is supported')
    dtype=COMPONENT[a['componentType']]; w=WIDTH[a['type']]
    item=dtype.itemsize*w
    stride=view.get('byteStride',item)
    offset=view.get('byteOffset',0)+a.get('byteOffset',0)
    if stride<item or (offset+(a['count']-1)*stride+item)>len(binary):
        raise ValueError('Accessor out of BIN bounds')
    return np.ndarray((a['count'],w),dtype=dtype,buffer=binary,offset=offset,
                      strides=(stride,dtype.itemsize)).copy()


def make_atlas(materials,colors):
    image=Image.new('RGB',(1024,1024),(0,0,0))
    orm=Image.new('RGB',(1024,1024),(255,210,0))
    # Eight columns / four rows, 128x256 pixel panels. A 12-pixel gutter
    # prevents cross-material bilinear sampling and mipmap edge contamination.
    for i,mat in enumerate(materials):
        name=mat['name'];rgb=decode_hex(colors[name]);col,row=i%8,i//8
        left=col*128;top=row*256
        x0,y0,x1,y1=left+4,top+4,left+124,top+252
        draw=ImageDraw.Draw(image)
        # Subtle deterministic variations in the material surface; no black
        # vertex-colour masks or reliance on imported per-primitive tinting.
        for yy in range(y0,y1):
            # Small variation preserves the clearly readable team colours.
            fac=0.965+0.035*math.sin((yy-y0)*0.068 + i*.9)
            row_rgb=tuple(min(255,max(0,int(v*fac))) for v in rgb)
            draw.line((x0,yy,x1,yy),fill=row_rgb)
        pbr=mat.get('pbrMetallicRoughness',{})
        metallic=int(max(0,min(1,float(pbr.get('metallicFactor',0.0))))*255)
        roughness=int(max(0.35,min(1,float(pbr.get('roughnessFactor',.78))))*255)
        ImageDraw.Draw(orm).rectangle((x0,y0,x1,y1),fill=(255,roughness,metallic))
    bio=BytesIO(); image.save(bio,format='PNG',optimize=True); color_png=bio.getvalue()
    bio=BytesIO(); orm.save(bio,format='PNG',optimize=True); orm_png=bio.getvalue()
    return color_png,orm_png


def build_atlas_glb(source:Path,target:Path,palette:Path):
    source,target,palette=map(Path,(source,target,palette))
    if source.resolve()==target.resolve():raise ValueError('Source and target must differ')
    doc,chunks=read_glb(source)
    binary=next(b for kind,b in chunks if kind==GLB_BIN)
    palette_doc=json.loads(palette.read_text(encoding='utf-8'))
    colors=dict(palette_doc['materials'])
    colors.setdefault('jay.shoes_sole','#79869D')
    if set(colors)!=set(MATERIAL_ORDER):raise ValueError('Palette must contain all 22 named source materials')
    old_materials=doc['materials'];old_primitives=doc['meshes'][0]['primitives']
    if len(old_materials)!=22 or len(old_primitives)!=22 or len(doc['skins'])!=1:
        raise ValueError('Input must be the normalized 22-material one-skin Enemy GLB')
    if [m['name'] for m in old_materials]!=list(MATERIAL_ORDER):
        raise ValueError('Unexpected material order: refusing unsafe remap')
    if any(p.get('targets') for p in old_primitives):raise ValueError('Morph targets would need an explicit merge')
    original_names=[a['name'] for a in doc.get('animations',[])]
    if set(original_names)!={'Idle_Subtle','Walk','Hit_Chest','Hit_Knockback_RM'}:raise ValueError('Missing original skeleton clips')
    # Preserve source skeletal animation records, but compact referenced
    # buffer data instead of carrying redundant textures/UV maps forever.
    result=deepcopy(doc)
    result['accessors']=[];result['bufferViews']=[]
    output=bytearray();remap={}
    def add(blob,component,shape,count,*,target_kind=None,normalized=False,minmax=None):
        pad=(-len(output))%4;output.extend(b'\x00'*pad)
        off=len(output);output.extend(blob)
        view={'buffer':0,'byteOffset':off,'byteLength':len(blob)}
        if target_kind:view['target']=target_kind
        result['bufferViews'].append(view)
        acc={'bufferView':len(result['bufferViews'])-1,'componentType':component,
             'count':int(count),'type':shape}
        if normalized:acc['normalized']=True
        if minmax:
            acc['min']=[float(v) for v in minmax[0]]
            acc['max']=[float(v) for v in minmax[1]]
        result['accessors'].append(acc)
        return len(result['accessors'])-1
    def copy_accessor(idx):
        if idx not in remap:
            a=doc['accessors'][idx]
            arr=read_array(doc,binary,idx)
            remap[idx]=add(arr.tobytes(),a['componentType'],a['type'],a['count'],
                       normalized=a.get('normalized',False),
                       minmax=(a['min'],a['max']) if 'min' in a and 'max' in a else None)
        return remap[idx]
    for skin in result['skins']:
        if 'inverseBindMatrices' in skin:skin['inverseBindMatrices']=copy_accessor(skin['inverseBindMatrices'])
    for anim in result.get('animations',[]):
        for sampler in anim['samplers']:
            sampler['input']=copy_accessor(sampler['input'])
            sampler['output']=copy_accessor(sampler['output'])
    pos=[];norm=[];joints=[];weights=[];uv=[];indices=[];offset=0;part_records=[]
    for i,p in enumerate(old_primitives):
        attrs=p['attributes']
        if p.get('mode',4)!=4:raise ValueError('Expected triangle lists')
        xyz=read_array(doc,binary,attrs['POSITION']).astype(np.float32)
        nor=read_array(doc,binary,attrs['NORMAL']).astype(np.float32)
        ji=read_array(doc,binary,attrs['JOINTS_0']).astype(np.uint16)
        we=read_array(doc,binary,attrs['WEIGHTS_0']).astype(np.float32)
        if not(len(xyz)==len(nor)==len(ji)==len(we)):raise ValueError('Mismatched source attribute counts')
        if np.max(ji)>=66:raise ValueError('Source references nonexistent joints')
        if not np.isfinite(xyz).all() or not np.isfinite(we).all():raise ValueError('Invalid source vertex data')
        if len(xyz)>=200000 or len(xyz)==0:raise ValueError('Unsafe vertex count')
        index_array=read_array(doc,binary,p['indices']).reshape(-1).astype(np.uint32)
        if len(index_array)%3 or index_array.max()>=len(xyz):raise ValueError('Invalid source triangles')
        # Preserve the UV pattern of the original material in its own atlas cell.
        original_uv=read_array(doc,binary,attrs['TEXCOORD_0']).astype(np.float32)
        cell_x=i%8;cell_y=i//8
        subuv=np.mod(original_uv,1.0)
        atlas_uv=np.empty_like(subuv)
        atlas_uv[:,0]=(cell_x+(0.09+0.82*subuv[:,0]))/8
        atlas_uv[:,1]=1-(cell_y+(0.09+0.82*subuv[:,1]))/4
        pos.append(xyz);norm.append(nor);joints.append(ji);weights.append(we)
        uv.append(atlas_uv);indices.append(index_array+offset)
        part_records.append({'name':old_materials[p['material']]['name'],
                             'start_index':sum(len(a) for a in indices[:-1]),
                             'index_count':len(index_array),'vertices':len(xyz)})
        offset+=len(xyz)
    pos=np.concatenate(pos);norm=np.concatenate(norm);joints=np.concatenate(joints)
    weights=np.concatenate(weights);uv=np.concatenate(uv);indices=np.concatenate(indices)
    attrs={
        'POSITION':add(pos.tobytes(),5126,'VEC3',len(pos),target_kind=34962,
                       minmax=(pos.min(axis=0),pos.max(axis=0))),
        'NORMAL':add(norm.tobytes(),5126,'VEC3',len(norm),target_kind=34962),
        'TEXCOORD_0':add(uv.tobytes(),5126,'VEC2',len(uv),target_kind=34962),
        'JOINTS_0':add(joints.tobytes(),5123,'VEC4',len(joints),target_kind=34962),
        'WEIGHTS_0':add(weights.tobytes(),5126,'VEC4',len(weights),target_kind=34962)}
    index_acc=add(indices.tobytes(),5125,'SCALAR',len(indices),target_kind=34963,
                  minmax=([int(indices.min())],[int(indices.max())]))
    result['meshes'][0]['primitives']=[{'attributes':attrs,'indices':index_acc,
                                      'material':0,'mode':4}]
    result['meshes'][0]['name']='Enemy_One_Skinned_Mesh_One_PBR_Atlas'
    color_png,orm_png=make_atlas(old_materials,colors)
    images=[]
    for image_name,png in (('Enemy_Color_Atlas',color_png),('Enemy_MetallicRoughness_Atlas',orm_png)):
        pad=(-len(output))%4;output.extend(b'\x00'*pad);off=len(output)
        output.extend(png)
        result['bufferViews'].append({'buffer':0,'byteOffset':off,'byteLength':len(png)})
        images.append({'name':image_name,'mimeType':'image/png','bufferView':len(result['bufferViews'])-1})
    result['images']=images
    result['samplers']=[{'magFilter':9729,'minFilter':9987,'wrapS':33071,'wrapT':33071}]
    result['textures']=[{'sampler':0,'source':0},{'sampler':0,'source':1}]
    result['materials']=[{'name':'Enemy_OrangeTeam_Atlas_PBR',
        'pbrMetallicRoughness':{'baseColorFactor':[1.,1.,1.,1.],
            'baseColorTexture':{'index':0,'texCoord':0},
            'metallicRoughnessTexture':{'index':1,'texCoord':0},
            'metallicFactor':1.,'roughnessFactor':1.},
        'doubleSided':True,'alphaMode':'OPAQUE'}]
    result.pop('extensionsUsed',None)
    result.pop('extensionsRequired',None)
    result['buffers']=[{'byteLength':len(output)+((-len(output))%4)}]
    output.extend(b'\x00'*((-len(output))%4))
    result.setdefault('extras',{})['behzad_atlas_conversion']={
       'version':2,'source_materials':22,'source_primitives':22,
       'source_hash_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
       'original_animation_names':original_names,
       'part_index_ranges':part_records,
       'source_part_pbr':[{'name':m['name'],
                           'metallicFactor':m.get('pbrMetallicRoughness',{}).get('metallicFactor',0.),
                           'roughnessFactor':m.get('pbrMetallicRoughness',{}).get('roughnessFactor',.78)}
                          for m in old_materials],
       'reason':'Reliable single-material GPU rendering (same topology as Player.glb)'}
    # Old 0.15.4 metadata is only historical now.
    result['extras'].pop('behzad_surface_repair',None)
    result['asset']['generator']='Behzad Color Studio 0.15.5 atlas converter; source: '+doc['asset'].get('generator','glTF 2.0')
    target.parent.mkdir(parents=True,exist_ok=True)
    write_glb(result,[(0,b''),(GLB_BIN,bytes(output))],target)
    check,chunks2=read_glb(target)
    if len(check['meshes'][0]['primitives'])!=1 or len(check['skins'])!=1 or len(check['materials'])!=1:
        raise AssertionError('GPU-friendly atlas topology did not persist')
    if check['animations']!=result['animations'] or check['nodes']!=doc['nodes'] or check['skins'][0]['joints']!=doc['skins'][0]['joints']:
        raise AssertionError('Lost original animation, bone nodes, or skeleton joint order')
    return {'file':str(target),'bytes':target.stat().st_size,'vertices':len(pos),'triangles':len(indices)//3,
            'original_parts':22,'parts_in_one_mesh':len(check['meshes'][0]['primitives']),
            'skinned_joints':len(doc['skins'][0]['joints']),'animations':original_names,
            'atlas_images':len(check['images'])}


def main():
    p=argparse.ArgumentParser(description='Safe Enemy GLB one-material PBR atlas conversion')
    p.add_argument('source',type=Path);p.add_argument('target',type=Path)
    p.add_argument('--palette',type=Path,default=Path(__file__).resolve().parents[1]/'assets/models/robots/enemy_palette.json')
    args=p.parse_args()
    print(json.dumps(build_atlas_glb(args.source,args.target,args.palette),indent=2))

if __name__=='__main__':main()
