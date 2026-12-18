"""Smooth isometric / elevated top / side-follow camera rig."""
from __future__ import annotations
import math
from panda3d.core import Vec3

class CameraRig:
    def __init__(self,base,match):
        self.base=base;self.match=match
        self.mode=0
        self.distance=1.0
        self.cinematic=match.spec.cinematic_settings
        self.shake_age=2.
        self.shake_strength=0.
        self.shake_clock=0.
        self.look=Vec3(0,0,.7)
        self.base.camLens.setFov(self.cinematic.camera_fov if self.cinematic.enabled else 62)
        self.base.camLens.setNearFar(.1,600)
        self.base.camera.setPos(0,-37,30)
        self.base.camera.lookAt(self.look)

    def impact(self,force=1.):
        """Bounded camera-only feedback; does not move the game actors."""
        if self.cinematic.enabled and self.cinematic.impact_shake>0:
            self.shake_age=0.
            self.shake_strength=min(1.,max(0.,float(force)))*self.cinematic.impact_shake

    def cycle(self):self.mode=(self.mode+1)%3
    def zoom(self,delta):self.distance=max(.80,min(1.35,self.distance+delta))

    def update(self,dt):
        p1=self.match.runners[1];p2=self.match.runners[2]
        center=Vec3((p1.x+p2.x)*.18,(p1.y+p2.y)*.18,.72)
        if self.mode==0:
            target=center+Vec3(0,-35.8*self.distance,29.0*self.distance)
        elif self.mode==1:
            target=center+Vec3(0,-18.5*self.distance,39.0*self.distance)
        else:
            target=Vec3(p1.x,p1.y,.6)+Vec3(0,-19*self.distance,18*self.distance)
            center=Vec3(p1.x,p1.y,1)
        smoothing=1-math.exp(-dt*4.2)
        self.look+=(center-self.look)*smoothing
        pos=self.base.camera.getPos()-getattr(self,'_shake_offset',Vec3(0,0,0))
        # Recover the damped camera position *without* retaining the last shake.
        self.base.camera.setPos(pos+(target-pos)*smoothing)
        self.base.camera.lookAt(self.look)
        if self.shake_age<.55:
            self.shake_age+=max(0.,min(float(dt),.09))
            self.shake_clock+=max(0.,min(float(dt),.09))
            decay=max(0.,1.-self.shake_age/.55)**2*self.shake_strength
            offset=Vec3(math.sin(self.shake_clock*57.)*.17*decay,
                        math.cos(self.shake_clock*61.)*.12*decay,
                        math.sin(self.shake_clock*41.)*.15*decay)
            self.base.camera.setPos(self.base.camera.getPos()+offset)
            # Keep interpolation independent from visual shake on the next frame.
            self._shake_offset=offset
        else:
            self._shake_offset=Vec3(0,0,0)
