"""Report genuine embedded skeleton/animations/materials, without Panda3D.

Used in Windows preflight before any executable is promoted. Does not verify
GPU skinning or the live PBR shader: the EXE smoke test must do that.
"""
from __future__ import annotations
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from game.player.rigged_assets import load_manifest
from game.player.glb_info import inspect_glb
from tools.normalize_multi_skin_glb import read_glb


def inspect_characters():
    rigs=load_manifest(ROOT/'assets/models/robots')
    if set(rigs)!={1,2} or not all(rig.embedded for rig in rigs.values()):
        raise ValueError('Both players must use bundled animated GLB models')
    output={}
    for team in (1,2):
        spec=rigs[team]
        info=inspect_glb(spec.model)
        if info.pbr_materials<1 or info.images<1:
            raise ValueError('GLB is missing PBR materials or texture images: '+spec.model.name)
        document,_=read_glb(spec.model)
        primitive_count=sum(len(mesh['primitives']) for mesh in document['meshes'])
        if info.skins!=1 or info.meshes!=1:
            raise ValueError(f'{spec.model.name} must have exactly one skinned mesh and one Skin for panda3d-gltf (found {info.meshes} meshes, {info.skins} skins)')
        if team==2 and spec.model.name=='Enemy.glb':
            if primitive_count!=1 or len(document.get('materials',[]))!=1:
                raise ValueError('Enemy GLB must use ONE PBR atlas material and ONE skinned primitive')
            extra=document.get('extras',{}).get('behzad_atlas_conversion',{})
            if extra.get('version')!=2 or extra.get('source_primitives')!=22 or len(extra.get('part_index_ranges',[]))!=22:
                raise ValueError('Enemy GLB missing verified original 22-part atlas conversion metadata')
            if len(document.get('images',[]))!=2 or len(document.get('textures',[]))!=2:
                raise ValueError('Enemy GLB must contain one colour atlas and one metallic-roughness atlas')
            material=document['materials'][0]['pbrMetallicRoughness']
            if material.get('baseColorTexture',{}).get('index')!=0 or material.get('metallicRoughnessTexture',{}).get('index')!=1:
                raise ValueError('Enemy GLB PBR atlas channels not connected')
        required={'Idle_Subtle','Walk','Hit_Chest','Hit_Knockback_RM','Sprint','Victory','Defeat'}
        if not required.issubset(set(info.animations)) or (spec.model.name in ('Player.glb','Enemy.glb') and len(info.animations)!=7):
            raise ValueError('GLB required animation missing: '+spec.model.name)
        output[str(team)]={
            'file':spec.model.name,'bytes':spec.model.stat().st_size,
            'skins':info.skins,'joints':info.joints,'meshes':info.meshes,
            'mesh_primitives':primitive_count,
            'materials':info.materials,'pbr_materials':info.pbr_materials,
            'embedded_images':info.images,'animations':list(info.animations),
            'note':'GLB structure validated; Panda3D rendering and GPU animation need Windows EXE smoke test.'}
    return output


def live_actor_check():
    """Probe the real Panda3D GLB loader, not just the GLB JSON structure."""
    import gltf  # register plugin with Panda3D's loader
    from direct.showbase.ShowBase import ShowBase
    from game.player.rigged_assets import try_attach_actor
    base=ShowBase(windowType='none')
    root=base.render.attachNewNode('bct_actor_validation')
    try:
        for team in (1,2):
            rig=try_attach_actor(root,team,base=ROOT/'assets/models/robots')
            if not rig:
                raise ValueError(f'Player {team} fell back to a procedural model')
            actor,mount,blueprint=rig
            try:
                names=set(map(str,actor.getAnimNames()))
                for clip in blueprint.clips.values():
                    if clip not in names:
                        raise ValueError(f'Player {team} missing real animation: {clip}')
                    frames=actor.getNumFrames(clip)
                    if frames < 2:
                        raise ValueError(f'Player {team} {clip}: no usable skeletal keyframes (frames={frames})')
                    actor.pose(clip,frames//2)  # sample an actual animated frame, not only the clip name
                    actor.loop(clip)
                    actor.stop(clip)
                if actor.findAllMatches('**/+GeomNode').getNumPaths()==0:
                    raise ValueError(f'Player {team} loaded no visible mesh geometry')
                print(f'[ACTOR OK] team={team} model={blueprint.model.name} animations={sorted(names)}',flush=True)
            finally:
                actor.cleanup()
                mount.removeNode()
    finally:
        base.destroy()


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true',help='Additionally load both Actors in Panda3D (requires runtime dependencies)')
    args=parser.parse_args()
    print(json.dumps(inspect_characters(),ensure_ascii=False,indent=2))
    if args.live:live_actor_check()
