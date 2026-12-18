"""Timed bomb models and fuse indicator, synchronized with the authoritative match.

The grenade is an actual 3D mesh visible while travelling and waiting; collision
and hits are resolved independently in game.core.state, never by the renderer.
"""
from __future__ import annotations
from math import pi, sin
from panda3d.core import TransparencyAttrib
from game.territory.geometry import uv_sphere, cylinder, torus
from game.physics.world import ballistic_arc

class GrenadeVisuals:
    def __init__(self, world):
        self.root=world.root.attachNewNode('timed_damage_grenade_visuals')
        self.nodes={}
        self.elapsed=0.
        self.sphere=uv_sphere('paint_bomb_body',stacks=9,slices=14)
        self.cap=cylinder('paint_bomb_fuse',radius=.08,height=.18,segments=10)
        self.ring=torus('paint_bomb_warning',major=.50,minor=.035,segments=30,tube_segments=6)

    def _create(self,entry):
        team=entry['owner']
        color=(.12,.75,1.,1.) if team==1 else (1.,.49,.10,1.)
        pivot=self.root.attachNewNode(f"grenade_{entry['id']}")
        body=pivot.attachNewNode(self.sphere)
        body.setScale(.40)
        body.setColor(.075,.105,.18,1)
        body.setMaterialOff(1)
        stripe=pivot.attachNewNode(self.ring)
        stripe.setScale(.68,.68,.68)
        stripe.setZ(.04)
        stripe.setColor(*color)
        stripe.setLightOff(1)
        cap=pivot.attachNewNode(self.cap)
        cap.setPos(0,0,.42)
        cap.setColor(.92,.93,.95,1)
        cap.setLightOff(1)
        indicator=self.root.attachNewNode(self.ring)
        indicator.setColor(color[0],color[1],color[2],.7)
        indicator.setLightOff(1)
        indicator.setTransparency(TransparencyAttrib.MAlpha)
        indicator.setDepthWrite(False)
        self.nodes[entry['id']]=(pivot,indicator,stripe)

    def update(self,match,dt):
        self.elapsed+=max(0.,dt)
        live=set()
        for item in match.grenades:
            gid=item['id'];live.add(gid)
            if gid not in self.nodes:self._create(item)
            pivot,indicator,stripe=self.nodes[gid]
            fuse=max(item['fuse'],1e-6)
            progress=max(0.,min(1.,1-item['remaining']/fuse))
            fly=min(1.,progress/.20)
            x,y,z=ballistic_arc((item['origin_x'],item['origin_y'],.70),
                                 (item['x'],item['y'],.70),fly)
            pivot.setPos(x,y,z)
            pivot.setH(self.elapsed*120)
            indicator.setPos(item['x'],item['y'],.32)
            indicator.setScale(match.spec.grenade.radius_tiles*match.spec.tile_size*2.0)
            blink=.25+.45*(.5+.5*sin(2*pi*(3+progress*5)*self.elapsed))
            indicator.setColorScale(1,1,1,blink)
            stripe.setColorScale(1,1,1,.6+.4*sin(2*pi*4*self.elapsed)**2)
        for gid in set(self.nodes)-live:
            pivot,indicator,_=self.nodes.pop(gid)
            pivot.removeNode();indicator.removeNode()

    def clear(self):
        self.nodes.clear()
        self.root.removeNode()
