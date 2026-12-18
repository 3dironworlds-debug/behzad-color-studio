"""Standalone Windows Panda3D appearance viewer for bundled GLB Actors.

This does not substitute for the game's two-player GPU screenshot: it allows
manual material/facing verification before shipping the next update.
"""
from __future__ import annotations
import sys
import argparse
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from panda3d.core import loadPrcFileData, AmbientLight, DirectionalLight, Vec3, WindowProperties, Filename
loadPrcFileData('','win-size 1100 700\nwindow-title Behzad Color Studio 0.17.11.2 - GLB Animation Studio\nsync-video 1')
from direct.showbase.ShowBase import ShowBase
from game.player.rigged_assets import try_attach_actor, load_manifest, RigBlueprint
from game.player.skeletal_animation import SkeletalAnimationController
from game.territory.pbr_pipeline import install_pbr


class Viewer(ShowBase):
    def __init__(self, smoke_out=None,team=None,model=None,initial_clip='idle'):
        super().__init__()
        self.disableMouse()
        self.setBackgroundColor(.16,.21,.31,1)
        self.pbr_pipeline=install_pbr(self,'balanced')
        al=AmbientLight('actor_preview_ambient');al.setColor((.50,.55,.64,1))
        self.render.setLight(self.render.attachNewNode(al))
        key=DirectionalLight('actor_preview_key');key.setColor((1.1,1.04,.95,1))
        k=self.render.attachNewNode(key);k.setHpr(-35,-50,0);self.render.setLight(k)
        fill=DirectionalLight('actor_preview_fill');fill.setColor((.50,.67,.98,1))
        f=self.render.attachNewNode(fill);f.setHpr(120,-20,0);self.render.setLight(f)
        self.camera.setPos(0,8.5,3.0);self.camera.lookAt(0,0,1.35)
        self.actors=[]
        self.directors=[]
        self.walking=False
        self.boosted=False
        self.slowed=False
        self.preview_result=None  # None, victory, defeat
        if model is not None:
            from game.player.character_authoring import CLIPS, validate_glb
            from direct.actor.Actor import Actor
            import gltf
            path=Path(model).resolve(strict=True)
            validate_glb(path)
        chosen=((team,0.),) if team in (1,2) else ((1,-1.65),(2,1.65))
        for team,x in chosen:
            root=self.render.attachNewNode('team_'+str(team));root.setPos(x,0,0)
            if model is None:
                actor,mount,bp=try_attach_actor(root,team)
            else:
                bp=RigBlueprint(path,dict(CLIPS),1.,180.,0.,True,1.18)
                actor=Actor(str(path));actor.setBlend(frameBlend=True)
                missing=set(CLIPS.values())-set(actor.getAnimNames())
                if missing:
                    actor.cleanup()
                    raise ValueError('Panda3D Actor cannot load GLB clips: '+str(sorted(missing)))
                mount=root.attachNewNode('imported_character');actor.reparentTo(mount)
                actor.loop(bp.clips['idle'])

            # Default north-running gameplay heading shows the model facing +Y.
            mount.setH(bp.forward_offset)
            director=SkeletalAnimationController(actor,bp.clips,walk_cadence=bp.walk_cadence,
                walk_fade_in=bp.walk_fade_in,walk_fade_out=bp.walk_fade_out,
                hit_fade_in=bp.hit_fade_in,hit_fade_out=bp.hit_fade_out)
            self.directors.append(director)
            self.actors.append((actor,mount))
        if initial_clip=='run':self.walking=True
        elif initial_clip=='sprint':self.walking=True;self.boosted=True
        elif initial_clip=='victory':self.preview_result=True
        elif initial_clip=='defeat':self.preview_result=False
        elif initial_clip in ('hit','knockback'):
            for director in self.directors:director.react(initial_clip)
        from direct.gui.OnscreenText import OnscreenText
        from panda3d.core import TextNode
        self._help_overlay=OnscreenText(text='1 Idle  2 Walk  3 Hit  4 Knockback  5 Boost  6 Slow\n7 Victory  8 Defeat  9 Sprint  0 Reset  |  Arrows: Rotate  |  Esc: Exit',
                                        pos=(-1.25,.91),scale=.045,align=TextNode.ALeft,fg=(.88,.94,1.,1.),
                                        mayChange=False)
        self.accept('arrow_left',lambda:self.spin(18))
        self.accept('arrow_right',lambda:self.spin(-18))
        self.accept('1',lambda:self.animation('idle'))
        self.accept('2',lambda:self.animation('run'))
        self.accept('3',lambda:self.animation('hit'))
        self.accept('4',lambda:self.animation('knockback'))
        self.accept('5',self.toggle_boost)
        self.accept('6',self.toggle_slow)
        self.accept('7',lambda:self.preview_finish(True))
        self.accept('8',lambda:self.preview_finish(False))
        self.accept('9',self.preview_sprint)
        self.accept('0',self.preview_reset)
        self.accept('[',lambda:self.change_cadence(-.05))
        self.accept(']',lambda:self.change_cadence(.05))
        self.accept('space',self.toggle_walk)
        self.accept('p',self.capture)
        self.accept('escape',self.userExit)
        if smoke_out is not None:
            self.smoke_out=Path(smoke_out).resolve()
            self.taskMgr.doMethodLater(2.0,self._smoke_capture,'material-smoke-capture')
        self.taskMgr.add(self.update_animation,'glb-animation-blender')
        print('Actor studio: 1 idle | 2 Walk | 3 hit | 4 knockback | 5 boost | 6 slow | 7 Victory | 8 Defeat | 9 Sprint | 0 reset | [ ] Walk cadence | P screenshot',flush=True)

    def _smoke_capture(self,task):
        from tools.character_color_smoke import check_enemy_colour
        self.smoke_out.parent.mkdir(parents=True,exist_ok=True)
        self.graphicsEngine.renderFrame()
        self.win.saveScreenshot(Filename.fromOsSpecific(str(self.smoke_out)))
        print('[LIVE GPU MATERIAL TEST]',check_enemy_colour(self.smoke_out),flush=True)
        self.userExit()
        return task.done

    def spin(self,degrees):
        for _,mount in self.actors:mount.setH((mount.getH()+degrees)%360)

    def animation(self,action):
        self.preview_result=None
        if action in ('idle','run'):
            self.walking=(action=='run')
        else:
            for director in self.directors:
                director.react(action)

    def preview_finish(self, won:bool):
        self.preview_result=won
        self.walking=False
        self.boosted=False
        self.slowed=False
        print('GLB victory clip' if won else 'GLB defeat clip',flush=True)

    def preview_sprint(self):
        self.preview_result=None
        self.walking=True
        self.boosted=True
        self.slowed=False
        print('GLB Sprint clip activated',flush=True)

    def preview_reset(self):
        self.preview_result=None
        self.walking=False
        self.boosted=False
        self.slowed=False

    def change_cadence(self,amount):
        for director in self.directors:
            director.walk_cadence=max(.65,min(1.8,round(director.walk_cadence+amount,2)))
        print('Walk cadence:',[director.walk_cadence for director in self.directors],flush=True)

    def toggle_walk(self):
        self.preview_result=None
        self.walking=not self.walking

    def toggle_boost(self):
        self.boosted=not self.boosted
        if self.boosted:self.slowed=False

    def toggle_slow(self):
        self.slowed=not self.slowed
        if self.slowed:self.boosted=False

    def update_animation(self,task):
        from direct.showbase.ShowBaseGlobal import globalClock
        dt=max(0.,min(.25,globalClock.getDt()))
        now=globalClock.getFrameTime()
        for director,(actor,mount) in zip(self.directors,self.actors):
            pose=director.update(dt,moving=self.walking,activity=float(self.walking),
                                 boosted=self.boosted,slowed=self.slowed,now=now,
                                 finished=self.preview_result is not None,
                                 won=self.preview_result is True)
            mount.setP(pose.visual_lean)
            mount.setR(pose.turn_roll)
            mount.setZ(pose.bounce)
        return task.cont

    def capture(self):
        out=Path.home()/'BehzadColorTerritory'/'diagnostics'/'character_preview_0158.png'
        out.parent.mkdir(parents=True,exist_ok=True)
        self.win.saveScreenshot(Filename.fromOsSpecific(str(out)))
        print('Screenshot saved:',out,flush=True)

    def destroy(self):
        if hasattr(self,'actors'):
            for director in getattr(self,'directors',[]):director.release()
            for actor,_ in self.actors:actor.cleanup()
            self.actors=[]
        super().destroy()

if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--smoke-output',type=Path,default=None)
    args.add_argument('--team',type=int,choices=(1,2),default=None)
    args.add_argument('--model',type=Path,default=None)
    args.add_argument('--clip',choices=('idle','run','sprint','hit','knockback','victory','defeat'),default='idle')
    cfg=args.parse_args()
    app=Viewer(cfg.smoke_output,team=cfg.team,model=cfg.model,initial_clip=cfg.clip)
    try:app.run()
    finally:app.destroy()
