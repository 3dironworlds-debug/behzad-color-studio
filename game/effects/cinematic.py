"""Cinematic colour-territory FX: bounded flame/smoke/embers + seeded rain.

No third-party particle plugin. Camera-facing textured quads use physically
motivated colour/size curves, drag, upward buoyancy and alpha falloff; this is
an optimized *stylized* flame material, not a volumetric combustion solver.
"""
from __future__ import annotations
import math
import random
from panda3d.core import CardMaker, TransparencyAttrib, PointLight
from game.ui.textures import ui_texture
from game.territory.scene_settings import effect_budget
from game.effects.particle_settings import ParticleLibrary

class CinematicFX:
    def __init__(self,arena):
        self.arena=arena
        self.settings=arena.spec.scene_settings
        self.quality=str(arena.base.game_settings.get('graphics_quality','balanced'))
        self.budget=effect_budget(self.quality)
        self.profiles=getattr(arena.spec,'particle_profiles',ParticleLibrary())
        self.rng=random.Random(self.settings.rain_seed)
        self.root=arena.root.attachNewNode('weather_fire_fx')
        cm=CardMaker('fx_sprite');cm.setFrame(-.5,.5,-.5,.5)
        self.template=cm.generate()
        self.textures={kind:ui_texture('textures',name) for kind,name in {
            'flame':'rocket_plume.png','smoke':'cinematic_smoke.png','rain':'rain_drop.png',
            'spark':'ember_glow.png','splash':'paint_mist.png'}.items()}
        self.pool={kind:[] for kind in self.textures}
        self.rain=[];self.bursts=[];self.lights=[]
        self.tick_count=0.;self.rain_accum=0.;self.light_clock=0.
        self.flash_seed=0
        self.next_lightning=8.+self.rng.random()*13.
        self.lightning_flash=None

    def _get_node(self,kind):
        pool=self.pool[kind]
        if pool:node=pool.pop()
        else:
            node=self.root.attachNewNode(self.template)
            node.setBillboardPointEye()
            node.setLightOff()
            node.setTransparency(TransparencyAttrib.MAlpha)
            node.setDepthWrite(False)
            node.setBin('transparent',14)
            node.setTexture(self.textures[kind],1)
            node.setTwoSided(True)
        node.show();node.setColorScale(1,1,1,1)
        return node

    def _recycle(self,node,kind):
        node.hide()
        self.pool[kind].append(node)

    def _push(self,kind,x,y,z,velocity,life,size,color):
        style=self.profiles.get('spark' if kind=='splash' else kind)
        if style.density==0:return False
        velocity=style.velocity(velocity)
        life=max(.05,min(4.,life*style.lifetime))
        size=max(.015,min(4.,size*style.size))
        color=style.tint_color(color)
        limit=self.budget['fire']+self.budget['smoke']
        if len(self.bursts)>=limit:return False
        node=self._get_node(kind)
        node.setPos(x,y,z);node.setScale(size);node.setColor(*color)
        self.bursts.append([node,kind,x,y,z,*velocity,0.,life,size,color])
        return True

    def blast(self,x,y,owner=1,scale=None):
        """Large coloured fireball, dense smoke, fast sparks and an expanding light.

        Called only on actual color bombs or chain powers, not per-frame.
        """
        if not self.settings.fire_enabled:return 0
        intensity=self.settings.fire_intensity
        scale=(self.settings.explosion_scale if scale is None else scale)
        rng=self.rng
        count=0
        team=(.12,.84,1.) if owner==1 else (1.,.48,.13)
        for i in range(self.profiles.get('flame').particle_count(int(24*intensity),self.budget['fire'])):
            theta=rng.uniform(0,math.tau);speed=rng.uniform(.55,4.7)*scale
            c=((1.,.82,.22,1.) if i%3==0 else (1.,.40,.10,1.) if i%3==1 else (*team,1.))
            count+=self._push('flame',x,y,.8+rng.random()*1.25,
                       (math.cos(theta)*speed,math.sin(theta)*speed,rng.uniform(.9,3.7)),
                       rng.uniform(.34,.85),rng.uniform(.7,1.7)*scale,c)
        for i in range(self.profiles.get('smoke').particle_count(int(15*self.settings.smoke_intensity),self.budget['smoke'])):
            theta=rng.uniform(0,math.tau)
            count+=self._push('smoke',x,y,1.0+rng.uniform(0,1.4),
                  (math.cos(theta)*rng.uniform(.1,1.2),math.sin(theta)*rng.uniform(.1,1.2),rng.uniform(.8,2.2)),
                  rng.uniform(1.1,2.5),rng.uniform(.7,1.8)*scale,(.22,.20,.31,.58))
        for i in range(self.profiles.get('spark').particle_count(int(22*self.settings.spark_intensity),self.budget['fire'])):
            theta=rng.uniform(0,math.tau);speed=rng.uniform(2.,8.)*scale
            count+=self._push('spark',x,y,1.1,(math.cos(theta)*speed,math.sin(theta)*speed,rng.uniform(1.2,5.3)),
                           rng.uniform(.32,1.1),rng.uniform(.09,.29)*scale,(1.,.75,.16,1.))
        if len(self.lights)<self.budget['lights']:
            source=PointLight('temporary_fire_glow')
            source.setColor((1.,.48,.12,1.))
            source.setAttenuation((1.,.03,.004))
            n=self.root.attachNewNode(source);n.setPos(x,y,1.9)
            self.arena.root.setLight(n)
            self.lights.append([n,0.,.38])
        return count

    def _rain_drop(self):
        if not self.settings.rain_enabled or self.settings.rain_intensity<=0:return
        style=self.profiles.get('rain')
        if style.density==0:return
        if len(self.rain)>=self.budget['rain']:return
        s=self.settings;r=self.rng
        x=r.uniform(-s.rain_radius,s.rain_radius)
        y=r.uniform(-s.rain_radius,s.rain_radius)
        z=r.uniform(7,32)
        n=self._get_node('rain')
        n.setPos(x,y,z)
        n.setScale((.035+r.random()*.035)*style.size,
                   (.52+r.random()*.43)*style.size,1.)
        n.setColor(*style.tint_color((.72,.84,1.,.36+r.random()*.33)))
        self.rain.append([n,x,y,z,r.uniform(.68,1.38)*style.speed,0.])

    def update(self,dt):
        dt=max(0.,min(.09,dt))
        self.tick_count+=dt
        s=self.settings
        if s.rain_enabled and s.lightning_enabled and self.tick_count>=self.next_lightning:
            self.next_lightning=self.tick_count+8.+self.rng.random()*13.
            if self.lightning_flash is None:
                source=PointLight('weather_lightning_flash')
                source.setAttenuation((1.,.002,.00001))
                node=self.root.attachNewNode(source)
                node.setPos(self.rng.uniform(-10,10),self.rng.uniform(-10,10),22)
                self.arena.root.setLight(node)
                self.lightning_flash=[node,0.,.19]
        if self.lightning_flash is not None:
            node,age,duration=self.lightning_flash
            age+=dt
            if age>=duration:
                self.arena.root.clearLight(node);node.removeNode()
                self.lightning_flash=None
            else:
                glow=max(0.,1.-age/duration)
                node.node().setColor((.82*glow,.87*glow,1.*glow,1.))
                self.lightning_flash=[node,age,duration]
        if s.rain_enabled and s.rain_intensity>0:
            # Rate depends on intensity, NOT frame rate. Hard cap prevents runaway.
            self.rain_accum=min(12.,self.rain_accum+dt*(60+260*s.rain_intensity)*
                                self.profiles.get('rain').density)
            while self.rain_accum>=1.:
                self._rain_drop();self.rain_accum-=1.
        active=[]
        for node,x,y,z,speed,age in self.rain:
            style=self.profiles.get('rain')
            age+=dt
            x+=dt*s.rain_wind*.65*style.spread
            z-=dt*s.rain_speed*speed*max(.1,style.gravity)
            if z<=.7 or age>=12.*style.lifetime:
                self._recycle(node,'rain')
                if s.impact_fx_enabled and self.rng.random()<.08*s.rain_intensity:
                    self._push('splash',x,y,.74,(0,0,.7),.32,.12,(.64,.84,1.,.57))
                continue
            node.setPos(x,y,z)
            active.append([node,x,y,z,speed,age])
        self.rain=active
        active=[]
        for node,kind,x,y,z,vx,vy,vz,age,life,size,color in self.bursts:
            age+=dt
            if age>=life:
                self._recycle(node,kind);continue
            decay=math.exp(-dt*(1.1 if kind=='smoke' else 2.4))
            vx*=decay;vy*=decay
            style=self.profiles.get('spark' if kind=='splash' else kind)
            vz+=(2.2 if kind in ('flame','smoke') else -9.8 if kind=='spark' else -1.)*dt*style.gravity
            x+=vx*dt;y+=vy*dt;z+=vz*dt
            progress=age/life
            enlargement=(.65+2.0*progress if kind=='smoke' else 1.15-.55*progress)
            node.setPos(x,y,max(.7,z));node.setScale(size*enlargement)
            node.setColorScale(1,1,1,max(0.,(1-progress)**(1.2 if kind=='smoke' else .76)))
            active.append([node,kind,x,y,z,vx,vy,vz,age,life,size,color])
        self.bursts=active
        alive=[]
        for node,age,ttl in self.lights:
            age+=dt
            if age>=ttl:
                self.arena.root.clearLight(node)
                node.removeNode();continue
            node.node().setColor((1.*(1-age/ttl),.45*(1-age/ttl),.12,1.))
            alive.append([node,age,ttl])
        self.lights=alive

    def clear(self):
        if self.lightning_flash is not None:
            node=self.lightning_flash[0]
            self.arena.root.clearLight(node);node.removeNode()
            self.lightning_flash=None
        for node,_,_ in self.lights:
            self.arena.root.clearLight(node)
        self.lights.clear();self.bursts.clear();self.rain.clear()
        for pool in self.pool.values():pool.clear()
        self.root.removeNode()
