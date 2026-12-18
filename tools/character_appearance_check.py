"""Independent GLB visual-material preflight: no GPU/Panda3D required.

Checks the authored PBR materials and the exact texture references the
renderer should use.  Live appearance needs the Windows GPU smoke test.
"""
from __future__ import annotations
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from game.player.rigged_assets import load_manifest
from tools.normalize_multi_skin_glb import read_glb


def appearance_report(root=None):
    if root is None:
        root=Path(__file__).resolve().parents[1]
    base=Path(root)/'assets/models/robots'
    rigs=load_manifest(base)
    out={}
    for team in (1,2):
        bp=rigs[team]
        doc,_=read_glb(bp.model)
        materials=doc.get('materials',[])
        images=doc.get('images',[])
        textures=doc.get('textures',[])
        if not materials or not images or not textures:
            raise ValueError(f'{bp.model.name}: GLB is missing PBR textures/materials')
        for mesh in doc.get('meshes',[]):
            for prim in mesh['primitives']:
                if prim.get('material') is None or not 0<=prim['material']<len(materials):
                    raise ValueError(f'{bp.model.name}: primitive missing PBR material')
        referenced=set()
        textured=[]
        for i,mat in enumerate(materials):
            pbr=mat.get('pbrMetallicRoughness')
            if pbr is None:raise ValueError(f'{bp.model.name}: material {i} not PBR')
            if 'baseColorTexture' in pbr:
                idx=pbr['baseColorTexture']['index']
                if not 0<=idx<len(textures):raise ValueError('PBR texture index out of range')
                source=textures[idx]['source']
                if not 0<=source<len(images):raise ValueError('PBR image index out of range')
                referenced.add(source);textured.append(i)
            else:
                color=pbr.get('baseColorFactor',[1,1,1,1])
                if len(color)!=4:raise ValueError('Invalid GLB baseColorFactor')
        if team==1 and bp.model.name=='Player.glb' and not textured:
            raise ValueError('Player authored base-color texture lost during conversion')
        if team==2 and bp.model.name=='Enemy.glb':
            from io import BytesIO
            from PIL import Image
            from tools.normalize_multi_skin_glb import GLB_BIN
            if len(materials)!=1 or len(textured)!=1 or len(images)!=2 or len(doc['meshes'][0]['primitives'])!=1:
                raise ValueError('Enemy GLB must use exactly one texture-atlas skinned primitive')
            extra=doc.get('extras',{}).get('behzad_atlas_conversion')
            if not extra or extra.get('version')!=2 or len(extra.get('part_index_ranges',[]))!=22:
                raise ValueError('Enemy GLB has no 22-part atlas provenance')
            # The CPU preflight verifies that the orange jacket is actually
            # represented by orange pixels INSIDE the referenced GLB texture,
            # not just in a JSON palette or a material name.
            from tools.normalize_multi_skin_glb import GLB_BIN
            _,chunks=read_glb(bp.model)
            binary=next(b for kind,b in chunks if kind==GLB_BIN)
            bv=doc['bufferViews'][images[0]['bufferView']]
            with Image.open(BytesIO(binary[bv['byteOffset']:bv['byteOffset']+bv['byteLength']])) as texture:
                if texture.size!=(1024,1024):raise ValueError('Wrong Enemy texture atlas dimensions')
                names=[part['name'] for part in extra['part_index_ranges']]
                index=names.index('jay.jacket_main');col,row=index%8,index//8
                r,g,b=texture.convert('RGB').getpixel((col*128+64,row*256+128))
                if not (r>180 and r>1.6*g and g>1.2*b):
                    raise ValueError('Enemy jacket is still black/not orange in the actual atlas')
        # The authored heading may be adjusted by the character editor.  It is
        # range-validated by load_manifest; live GPU facing is still required.
        out[str(team)]={'model':bp.model.name,'materials':len(materials),
                       'texture_images':len(images),'base_color_textured_materials':len(textured),
                       'calibrated_forward_offset':bp.forward_offset,
                       'note':'PBR structure verified, actual Windows GPU appearance not yet verified'}
    return out


if __name__=='__main__':
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    print(json.dumps(appearance_report(),ensure_ascii=False,indent=2))
