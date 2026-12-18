"""Lightweight procedural sky, clouds, distant neon architecture and energy portal.

All geometry is generated locally; no downloaded art, shader plugins, or extra runtime
packages. Strict fixed counts avoid GPU spikes and leave scope for LAN gameplay.
"""
from __future__ import annotations
import math
import random
from game.territory.water import WaterSystem
from game.core.performance import DecorativePacer
from game.effects.cinematic import CinematicFX
from panda3d.core import (Geom, GeomNode, GeomVertexData, GeomVertexFormat,
                          GeomVertexWriter, GeomTriangles, TransparencyAttrib)


def sky_gradient(name: str, stops: tuple, segments: int=36) -> GeomNode:
    """Build a sphere with per-vertex colors and inward-visible faces.

    Latitudes are sampled from pole to pole, with an interpolated gradient.
    This is a background mesh, not a physics surface or gameplay object.
    """
    levels = 20
    data=GeomVertexData(name,GeomVertexFormat.getV3c4(),Geom.UHStatic)
    position=GeomVertexWriter(data,'vertex')
    colors=GeomVertexWriter(data,'color')
    tris=GeomTriangles(Geom.UHStatic)
    for band in range(levels+1):
        t=band/levels
        latitude=math.pi/2-math.pi*t
        f=t*(len(stops)-1)
        index=min(int(f),len(stops)-2)
        mix=f-index
        c=tuple(stops[index][i]*(1-mix)+stops[index+1][i]*mix for i in range(3))
        for segment in range(segments+1):
            longitude=2*math.pi*segment/segments
            r=math.cos(latitude)
            position.addData3f(190*r*math.cos(longitude),190*r*math.sin(longitude),190*math.sin(latitude))
            colors.addData4f(*c,1)
    for band in range(levels):
        for segment in range(segments):
            i=band*(segments+1)+segment
            tris.addVertices(i,i+segments+1,i+1)
            tris.addVertices(i+1,i+segments+1,i+segments+2)
    tris.closePrimitive()
    geom=Geom(data);geom.addPrimitive(tris)
    node=GeomNode(name);node.addGeom(geom)
    return node


class Environment:
    def __init__(self,arena):
        self.arena=arena
        self.root=arena.root.attachNewNode('procedural_environment')
        self.theme=arena.theme
        quality=str(arena.base.game_settings.get('graphics_quality','balanced')).lower()
        self.high_quality=(quality=='high')
        self.time=0.
        self.decorative_pacer=DecorativePacer(30 if self.high_quality else 24)
        self.animated=[]
        self.stars=[]
        self._background()
        from game.territory.cinematic_lighting import CinematicLighting
        self.lighting=CinematicLighting(arena,self.sky_dome)
        self._landscape()
        self._portal()
        self._ambient_wisps()
        self.water=WaterSystem(arena,enabled=arena.spec.water_enabled)
        self.cinematic=CinematicFX(arena)

    def _background(self):
        dome=self.root.attachNewNode(sky_gradient('atmospheric_gradient',self.theme.sky))
        self.sky_dome=dome
        dome.setTwoSided(True)
        dome.setLightOff()
        dome.setFogOff()
        dome.setDepthWrite(False)
        dome.setDepthTest(False)
        dome.setBin('background',0)
        # Seeded star points, kept distant from the camera and game arena.
        rng=random.Random(881 if self.theme.key=='neon_city' else 210)
        count=(78 if self.high_quality else 48) if self.theme.key=='neon_city' else (24 if self.high_quality else 15)
        for i in range(count):
            angle=rng.uniform(.10,math.pi-.10)
            z=rng.uniform(24,100)
            radius=rng.uniform(98,135)
            x=radius*math.cos(angle)
            y=radius*math.sin(angle)
            star=self.arena.add_sphere(self.root,x,y,z,
                 scale=(.11,.11,.11) if i%5 else (.21,.21,.21),
                 color=(.57,.80,1,1) if i%3 else (1,.77,.97,1))
            star.setLightOff()
            self.stars.append(star)

    def _island(self,x,y,z,scale,color,accent):
        a=self.arena
        group=self.root.attachNewNode('distant_floating_island')
        group.setPos(x,y,z)
        a.add_sphere(group,0,0,-.65*scale,scale=(2.7*scale,1.7*scale,.8*scale),color=color)
        a.add_sphere(group,0,0,0,scale=(3*scale,2.05*scale,.35*scale),color=accent)
        for j in range(3):
            offset=(j-1)*.72*scale
            a.add_box(group,offset,0,.62*scale,(.34*scale,.42*scale,1.4*scale),color=color)
        crown=a.add_sphere(group,0,0,1.4*scale,scale=(.52*scale,)*3,color=accent)
        crown.setLightOff()
        return group

    def _landscape(self):
        a=self.arena;W,H=a.W,a.H
        if self.theme.key in ('sky_island','prism_garden'):
            self._island(-W/2-17,H/2+17,10,2.2,(.20,.18,.37,1),(.30,.65,.64,1))
            self._island(W/2+13,H/2+20,9.5,1.8,(.23,.17,.41,1),(.47,.76,.57,1))
            self._island(-W/2-5,H/2+30,15,1.1,(.21,.19,.36,1),(.72,.50,.73,1))
            rng=random.Random(212)
            for i in range(17 if self.high_quality else 11):
                x=rng.uniform(-W/2-25,W/2+25)
                y=rng.uniform(H/2+12,H/2+37)
                z=rng.uniform(7,23)
                cloud=self.root.attachNewNode('ambient_cloud')
                cloud.setPos(x,y,z)
                for dx,dy,dz,r in ((-2,0,0,1.3),(-.4,.2,.4,1.7),(1.7,0,-.1,1.1)):
                    a.add_sphere(cloud,dx,dy,dz,scale=(r*1.5,r*.63,r*.58),color=(.61,.58,.84,1))
                self.animated.append((cloud,'cloud',rng.uniform(0,math.tau),rng.uniform(.3,.8)))
        else:
            # Stylized futuristic skyline: skyscrapers and luminous roof caps.
            rng=random.Random(763)
            for side in (-1,1):
                for index in range(14 if self.high_quality else 9):
                    x=side*(W/2+9+rng.uniform(0,22))
                    y=H/2+rng.uniform(5,39)
                    height=rng.uniform(5,22)
                    width=rng.uniform(1.8,4.1)
                    a.add_box(self.root,x,y,height/2-4,(width,width,height),(.085,.065,.19,1))
                    a.add_box(self.root,x,y,height-4,(width+.15,width+.15,.24),self.theme.trim)
                    a.add_box(self.root,x,y,height*.57-4,(width+.09,width+.09,.13),self.theme.accent)
                    a.add_sphere(self.root,x,y,height-3.6,scale=(.18,.18,.18),color=(.98,.33,.97,1)).setLightOff()
        if self.theme.key=='prism_garden':
            self._crystal_garden()
        # Decorative, non-playable rings below the arena reinforce depth.
        for j in range(4):
            ring=a.add_ring(self.root,0,0,-2.5-j*.72,
                            major=max(W,H)*(.40-j*.036),minor=.045,
                            color=self.theme.trim if j%2 else self.theme.accent)
            ring.setLightOff()
            self.animated.append((ring,'ring',j*.35,1.))

    def _crystal_garden(self):
        """Procedural floating flower grove beside (never over) the play area.

        A fixed budget of models ensures the new setting does not scale with the
        number of captures or network messages.
        """
        a=self.arena;W,H=a.W,a.H
        rng=random.Random(88008)
        for i in range(14 if self.high_quality else 9):
            side=-1 if i%2 else 1
            x=side*(W/2+7+rng.random()*15)
            y=rng.uniform(-H/2-7,H/2+15)
            z=rng.uniform(1.6,4.0)
            group=self.root.attachNewNode('prism_garden_flower')
            group.setPos(x,y,z)
            scale=rng.uniform(.8,1.6)
            a.add_sphere(group,0,0,-.6*scale,
                scale=(1.2*scale,.95*scale,.32*scale),color=(.12,.35,.36,1))
            a.add_box(group,0,0,.45*scale,(.19*scale,.19*scale,1.65*scale),(.13,.52,.40,1))
            for j in range(6):
                ang=j*math.tau/6
                dx,dy=.72*math.cos(ang)*scale,.72*math.sin(ang)*scale
                petal=a.add_sphere(group,dx,dy,1.48*scale,
                    scale=(.45*scale,.38*scale,.26*scale),
                    color=(1.,.36,.66,1) if j%2 else (.48,.91,1.,1))
                petal.setLightOff()
            core=a.add_sphere(group,0,0,1.56*scale,
                scale=(.43*scale,)*3,color=(1.,.95,.52,1))
            core.setLightOff()
            self.animated.append((core,'flower',i*.41,.43*scale))
        # Suspended luminous arches frame the spectator-side crystal gardens.
        for j in range(3):
            arc=a.add_ring(self.root,(-1 if j%2 else 1)*(W/2+8+j*3),
                           H/2+11+j*4,8+j*2,
                           major=2.3+j*.4,minor=.09,
                           color=(.15,.95,.78,1) if j%2 else (1.,.50,.78,1))
            arc.setP(70);arc.setLightOff()
            self.animated.append((arc,'ring',j*.7,.55))

    def _ambient_wisps(self):
        """Very small bounded scenery FX budget, unique to this game environment."""
        a=self.arena
        rng=random.Random(41010)
        count=14 if self.high_quality else 7
        for index in range(count):
            side=1 if index%2 else -1
            x=side*(a.W/2+2.8+rng.random()*4)
            y=rng.uniform(-a.H/2-2,a.H/2+3)
            z=rng.uniform(1.7,4.5)
            wisp=a.add_sphere(self.root,x,y,z,
                scale=(.17,.17,.17),
                color=(.19,.88,1,1) if side==1 else (.97,.48,.88,1))
            wisp.setLightOff()
            self.animated.append((wisp,'wisp',index*.73,rng.uniform(.5,1.3)))

    def _portal(self):
        a=self.arena;H=a.H
        base=self.root.attachNewNode('sky_portal')
        base.setPos(0,H/2+14,7.8)
        a.add_box(base,0,0,-6.9,(4.4,2.7,1.7),self.theme.stone)
        for k in range(3):
            ring=a.add_ring(base,0,0,0,major=4.1-k*.37,minor=.10,
                  color=self.theme.accent if k==1 else self.theme.trim)
            ring.setP(90)
            ring.setLightOff()
            self.animated.append((ring,'portal',k*1.4,1. if k==0 else -.7))
        orb=a.add_sphere(base,0,0,0,scale=(1.2,.15,1.2),color=self.theme.accent)
        orb.setLightOff()
        self.animated.append((orb,'orb',0,1))

    def update(self,dt):
        self.time+=max(0,dt)
        self.lighting.update(dt)
        self.water.update(dt)
        self.cinematic.update(dt)
        decorative_dt=self.decorative_pacer.advance(dt)
        if not decorative_dt:return
        for node,kind,phase,speed in self.animated:
            if kind=='cloud':
                node.setX(node.getX()+decorative_dt*.085*speed)
                if node.getX()>self.arena.W/2+42:node.setX(-self.arena.W/2-42)
            elif kind=='wisp':
                node.setZ(node.getZ()+decorative_dt*.16*math.cos(self.time*1.2+phase))
                node.setScale(.17*(.8+.25*math.sin(self.time*2.+phase)))
            elif kind=='ring':node.setH(12*speed*self.time+phase*90)
            elif kind=='portal':node.setR(8*speed*self.time+phase*10)
            elif kind=='flower':node.setScale(speed*(1.+.10*math.sin(self.time*2.1+phase)))
            elif kind=='orb':node.setScale(1.2+.10*math.sin(self.time*1.6),.15,1.2+.10*math.sin(self.time*1.6))

    def destroy(self):
        self.lighting.destroy()
        self.cinematic.clear()
        self.water.destroy()
        self.root.removeNode()
