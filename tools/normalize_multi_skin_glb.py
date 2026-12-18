"""Lossless-for-visuals reorganisation of a multi-Skin glTF 2.0 character.

The supplied Enemy.glb has 22 SKIN references which all point to the same
joint indices and exactly identical inverse-bind MAT4 data. panda3d-gltf
1.3.0 does not handle multiple skinned meshes sharing one skeleton. This
utility consolidates the primitives under one skinned mesh / one Skin without
changing any binary buffer, accessor, material, texture or animation samples.

This is deliberately NOT a general model converter. If even one inverse bind
matrix, transform, bone reference or animation target is incompatible, stop
rather than silently corrupting the rig or baking its animations away.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
import json
from pathlib import Path
import struct

GLB_JSON=0x4E4F534A
GLB_BIN=0x004E4942


def read_glb(path: Path):
    raw=Path(path).read_bytes()
    if len(raw)<20:
        raise ValueError('Incomplete GLB file')
    magic,version,size=struct.unpack_from('<4sII',raw)
    if magic!=b'glTF' or version!=2 or size!=len(raw):
        raise ValueError('Expected a complete glTF 2.0 binary file')
    position=12
    chunks=[]
    while position<len(raw):
        if len(raw)-position<8:
            raise ValueError('Truncated GLB chunk')
        n,kind=struct.unpack_from('<II',raw,position)
        position+=8
        if n%4 or n<0 or position+n>len(raw):
            raise ValueError('Invalid GLB chunk alignment or length')
        chunks.append((kind,raw[position:position+n]))
        position+=n
    if not chunks or chunks[0][0]!=GLB_JSON or not any(kind==GLB_BIN for kind,_ in chunks):
        raise ValueError('Only GLB with JSON and BIN chunks is supported')
    data=json.loads(chunks[0][1].decode('utf-8'))
    return data,chunks


def accessor_bytes(document, binary:bytes, accessor_id:int) -> bytes:
    accessor=document['accessors'][accessor_id]
    if accessor['type']!='MAT4' or accessor['componentType']!=5126 or accessor.get('sparse'):
        raise ValueError('Inverse-bind matrices must be contiguous float32 MAT4 accessors')
    view=document['bufferViews'][accessor['bufferView']]
    if view.get('buffer',0)!=0:
        raise ValueError('Only first binary buffer supported')
    width=64
    stride=view.get('byteStride',width)
    offset=view.get('byteOffset',0)+accessor.get('byteOffset',0)
    count=accessor['count']
    if stride<width or offset<0 or offset+(count-1)*stride+width>len(binary):
        raise ValueError('Inverse-bind matrix data out of range')
    return b''.join(binary[offset+i*stride:offset+i*stride+width] for i in range(count))


def normalize_document(doc,bin_chunk):
    result=deepcopy(doc)
    scenes=result['scenes']
    nodes=result['nodes']
    meshes=result['meshes']
    skins=result['skins']
    if len(skins)<2 or len(meshes)<2:
        raise ValueError('Expected multi-skin rig (use original GLB for single-skin models)')
    if result.get('scene',0)>=len(scenes):
        raise ValueError('Invalid default GLB scene')
    active=scenes[result.get('scene',0)]
    roots=active['nodes']
    if len(roots)!=len(meshes) or any(index!=i for i,index in enumerate(roots[:1])):
        raise ValueError('Unexpected source scene root arrangement')
    mesh_nodes=[(node_id,node) for node_id,node in enumerate(nodes) if 'mesh' in node]
    if len(mesh_nodes)!=len(meshes):
        raise ValueError('Expected one node per mesh (all are skinned)')
    if [n.get('mesh') for _,n in mesh_nodes]!=list(range(len(meshes))):
        raise ValueError('Source mesh references are not 1:1')
    if [n.get('skin') for _,n in mesh_nodes]!=list(range(len(skins))):
        raise ValueError('Source Skin references are not 1:1')
    if set(roots)!={nid for nid,_ in mesh_nodes}:
        raise ValueError('Unexpected root hierarchy: cannot safely consolidate')
    for _,node in mesh_nodes[1:]:
        if any(k in node for k in ('children','matrix','translation','rotation','scale','weights','extensions')):
            raise ValueError('Secondary mesh node has its own transform or children')
    if any('weights' in node for _,node in mesh_nodes):
        raise ValueError('Morph target node weights require a separate conversion')
    ibm0=skins[0].get('inverseBindMatrices')
    if ibm0 is None:
        raise ValueError('Inverse-bind matrix accessor is required')
    first=accessor_bytes(result,bin_chunk,ibm0)
    for index,skin in enumerate(skins[1:],1):
        if skin.get('joints')!=skins[0].get('joints') or skin.get('skeleton')!=skins[0].get('skeleton'):
            raise ValueError(f'Skin {index} has a different skeleton')
        if skin.get('inverseBindMatrices') is None or accessor_bytes(result,bin_chunk,skin['inverseBindMatrices'])!=first:
            raise ValueError(f'Skin {index} has different inverse-bind matrices')
    keep_nodes=sorted(set(range(len(nodes)))-{nid for nid,_ in mesh_nodes[1:]})
    if keep_nodes!=list(range(max(keep_nodes)+1)):
        raise ValueError('Secondary mesh nodes are not located at the end; cannot preserve indices')
    remove_ids={nid for nid,_ in mesh_nodes[1:]}
    for anim in result.get('animations',[]):
        for channel in anim.get('channels',[]):
            if channel['target'].get('node') in remove_ids:
                raise ValueError('Animation directly targets a removed mesh node')
    for node in nodes:
        if any(child in remove_ids for child in node.get('children',[])):
            raise ValueError('Removed mesh node is still a child of a joint')
    consolidated=[]
    for mesh in meshes:
        for prim in mesh['primitives']:
            if 'material' in prim and prim['material']>=len(result.get('materials',[])):
                raise ValueError('Invalid primitive material index')
            consolidated.append(prim)
    meshes[0]['primitives']=consolidated
    meshes[0]['name']='Enemy_22_material_parts_one_rig'
    result['meshes']=meshes[:1]
    result['skins']=skins[:1]
    result['nodes']=nodes[:len(keep_nodes)]
    active['nodes']=[mesh_nodes[0][0]]
    result.setdefault('extras',{})['behzad_conversion']={
        'reason':'panda3d-gltf multi-skinned-mesh compatibility',
        'source_meshes':len(meshes), 'source_skins':len(skins),
        'preserved_primitives':len(consolidated),
        'animation_names':[a.get('name') for a in result.get('animations',[])]}
    return result


def write_glb(document,chunks,output):
    encoded=json.dumps(document,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    encoded+=b' ' * ((-len(encoded))%4)
    updated=[(GLB_JSON,encoded)]+chunks[1:]
    raw_chunks=b''.join(struct.pack('<II',len(data),kind)+data for kind,data in updated)
    result=struct.pack('<4sII',b'glTF',2,12+len(raw_chunks))+raw_chunks
    Path(output).write_bytes(result)


def convert(src,dst):
    doc,chunks=read_glb(Path(src))
    bin_chunk=next(data for kind,data in chunks if kind==GLB_BIN)
    normalized=normalize_document(doc,bin_chunk)
    write_glb(normalized,chunks,dst)
    check,reloaded=read_glb(Path(dst))
    assert len(check['skins'])==1 and len(check['meshes'])==1
    assert len(check['meshes'][0]['primitives'])==sum(len(m['primitives']) for m in doc['meshes'])
    assert [data for kind,data in chunks if kind==GLB_BIN]==[data for kind,data in reloaded if kind==GLB_BIN]
    assert check.get('animations')==doc.get('animations')
    assert check.get('materials')==doc.get('materials')
    assert check.get('images')==doc.get('images')
    return normalized


def main():
    parser=argparse.ArgumentParser(description='Normalize one compatible multi-skin GLB without modifying animation or PBR binary content')
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.source.resolve()==args.output.resolve():
        parser.error('Use a different output path, then replace the original after verification')
    result=convert(args.source,args.output)
    print('Normalized',args.output,'to',len(result['meshes']),'mesh /',len(result['skins']),'skin /',len(result['meshes'][0]['primitives']),'primitives')


if __name__=='__main__':main()
