"""Bounded 3D visuals for host-authoritative special powers.

Visuals follow authoritative Match.special_events and never change combat state.
Existing Player/Enemy GLBs are reused for ally-like powers; other powers use
small procedural meshes so Windows export stays self-contained.
"""
from __future__ import annotations
from math import pi, sin, cos, atan2, degrees
from panda3d.core import Vec3, Quat, TransparencyAttrib
from game.effects.flight_paths import missile_flight, jet_flight
from game.territory.geometry import cylinder, uv_sphere, mesh
from game.player.rigged_assets import try_attach_actor

class SpecialPowerVisuals:
    def __init__(self,world,particles=None):
        self.world=world
        self.particles=particles
        self._trail_previous={}
        self._local_clocks={}
        self.root=world.root.attachNewNode('authoritative-special-power-visuals')
        self.nodes={}
        self.elapsed=0.
        self.body=mesh('jet_tapered_fuselage',[
            ([(-1.7,-.13,0),(-1.7,.13,0),(-1.7,.13,.24),(-1.7,-.13,.24)],(-1,0,0)),
            ([(-1.7,-.13,0),(.40,-.35,0),(.40,.35,0),(-1.7,.13,0)],(0,0,-1)),
            ([(-1.7,-.13,.24),(.40,-.34,.40),(1.9,0,.25),(.40,.34,.40),(-1.7,.13,.24)],(0,0,1)),
            ([(-1.7,-.13,0),(.40,-.35,0),(1.9,0,.25),(.40,-.34,.40),(-1.7,-.13,.24)],(0,-1,0)),
            ([(-1.7,.13,0),(-1.7,.13,.24),(.40,.34,.40),(1.9,0,.25),(.40,.35,0)],(0,1,0))])
        self.wing=mesh('jet_swept_wings',[
            ([(-.95,-.27,.08),(.40,-2.20,.08),(1.,-2.23,.08),(.60,-.27,.08)],(0,0,1)),
            ([(.60,.27,.08),(1.,2.23,.08),(.40,2.20,.08),(-.95,.27,.08)],(0,0,1))])
        self.fin=mesh('jet_vertical_fin',[
            ([(-1.42,0,.18),(-.60,0,1.14),(.05,0,1.14),(.32,0,.20)],(0,1,0)),
            ([(-1.42,0,.18),(.32,0,.20),(.05,0,1.14),(-.60,0,1.14)],(0,-1,0))])
        self.arm=mesh('drone_arm',[
            ([(-.58,-.07,-.03),(.58,-.07,-.03),(.58,.07,-.03),(-.58,.07,-.03)],(0,0,-1)),
            ([(-.58,-.07,.03),(-.58,.07,.03),(.58,.07,.03),(.58,-.07,.03)],(0,0,1))])
        self.engine=cylinder('engine',.14,.50,segments=12)
        self.rocket=cylinder('rocket',.28,1.8,segments=16)
        self.nose=uv_sphere('rocket_nose',stacks=9,slices=14)
        self.beam=cylinder('orbital_beam',.36,1.0,segments=18)
        self.tornado_core=cylinder('tornado_core',.65,2.2,segments=20)
        self.shield_sphere=uv_sphere('shield_sphere',stacks=14,slices=20)
        self.virus_core=uv_sphere('virus_core',stacks=10,slices=16)
        self.portal_column=cylinder('portal_column',.92,.24,segments=26)

    def _team_color(self,owner):
        return (.10,.75,1,1) if owner==1 else (1,.47,.08,1)

    def _build(self,event):
        kind=event['kind'];owner=event['owner']
        team=self._team_color(owner)
        node=self.root.attachNewNode(f"{kind}_{event['id']}")
        actor=None
        if kind=='airstrike':
            node.setScale(1.12)
            fuselage=node.attachNewNode(self.body);fuselage.setColor(.68,.75,.83,1)
            wing=node.attachNewNode(self.wing);wing.setColor(.46,.56,.73,1)
            tail=node.attachNewNode(self.fin);tail.setColor(*team)
            canopy=node.attachNewNode(self.nose);canopy.setPos(.45,0,.35)
            canopy.setScale(.62,.28,.27);canopy.setColor(.06,.37,.66,1)
            for side in (-1,1):
                engine=node.attachNewNode(self.engine);engine.setPos(-.15,side*.65,-.15)
                engine.setH(90);engine.setColor(.12,.17,.25,1)
        elif kind=='missile':
            node.setScale(1.30)
            body=node.attachNewNode(self.rocket);body.setColor(.76,.82,.88,1)
            tip=node.attachNewNode(self.nose);tip.setScale(.26,.26,.34);tip.setZ(1.0);tip.setColor(*team)
            for axis in (-1,1):
                fin=node.attachNewNode(self.fin);fin.setScale(.28,.28,.45)
                fin.setH(0 if axis>0 else 180);fin.setPos(.22*axis,0,-.73);fin.setColor(.24,.29,.38,1)
            nozzle=node.attachNewNode(self.engine);nozzle.setScale(1.15,1.15,.55)
            nozzle.setPos(0,0,-.96);nozzle.setColor(.13,.15,.22,1)
        elif kind=='meteor_shower':
            node.setScale(1.22)
            body=node.attachNewNode(self.rocket);body.setScale(.88,.88,1.24);body.setColor(.68,.26,.16,1)
            tip=node.attachNewNode(self.nose);tip.setScale(.40,.40,.40);tip.setZ(1.28);tip.setColor(1.,.90,.58,1)
            shell=node.attachNewNode(self.nose);shell.setScale(.70,.70,.66);shell.setPos(0,0,.40)
            shell.setColor(.96,.48,.18,.82);shell.setTransparency(TransparencyAttrib.MAlpha)
        elif kind=='tornado':
            shell=node.attachNewNode(self.tornado_core)
            shell.setColor(team[0],team[1],team[2],.34);shell.setTransparency(TransparencyAttrib.MAlpha)
            for z,major,minor,color in ((.35,.75,.10,(1,1,1,.72)),(1.05,.48,.08,team),(1.75,.28,.06,(1,1,1,.60))):
                ring=self.world.add_ring(node,0,0,z,major=major,minor=minor,color=color)
                ring.setTransparency(TransparencyAttrib.MAlpha)
        elif kind=='orbital_laser':
            sat=node.attachNewNode(self.body);sat.setScale(.55);sat.setPos(0,0,9.4);sat.setH(90);sat.setColor(.70,.76,.88,1)
            wing=node.attachNewNode(self.wing);wing.setScale(.35);wing.setPos(0,0,9.4);wing.setColor(*team)
            beam=node.attachNewNode(self.beam);beam.setScale(1,1,8.3);beam.setPos(0,0,4.2)
            beam.setColor(team[0],team[1],team[2],.18);beam.setTransparency(TransparencyAttrib.MAlpha)
            core=node.attachNewNode(self.beam);core.setScale(.45,.45,8.3);core.setPos(0,0,4.2)
            core.setColor(1.,.95,.72,.28);core.setTransparency(TransparencyAttrib.MAlpha)
            warn=self.world.add_ring(node,0,0,.09,major=1.8,minor=.11,color=team);warn.setTransparency(TransparencyAttrib.MAlpha)
        elif kind=='dome':
            sphere=node.attachNewNode(self.shield_sphere)
            sphere.setScale(2.1,2.1,1.35);sphere.setPos(0,0,.72)
            sphere.setColor(team[0],team[1],team[2],.18);sphere.setTransparency(TransparencyAttrib.MAlpha)
            rim=self.world.add_ring(node,0,0,.12,major=1.85,minor=.08,color=(1,1,1,.74));rim.setTransparency(TransparencyAttrib.MAlpha)
        elif kind=='reclaim_wave':
            ring=self.world.add_ring(node,0,0,.12,major=.42,minor=.10,color=team);ring.setTransparency(TransparencyAttrib.MAlpha)
            halo=self.world.add_ring(node,0,0,.18,major=.76,minor=.05,color=(1,1,1,.56));halo.setTransparency(TransparencyAttrib.MAlpha)
        elif kind=='color_virus':
            core=node.attachNewNode(self.virus_core)
            core.setScale(.72,.72,.72);core.setPos(0,0,.72);core.setColor(.26,.98,.44,.48);core.setTransparency(TransparencyAttrib.MAlpha)
            for z,major,color in ((.30,.55,(.85,1,.90,.66)),(.84,.38,team),(1.22,.24,(.94,1,.96,.52))):
                ring=self.world.add_ring(node,0,0,z,major=major,minor=.06,color=color); ring.setTransparency(TransparencyAttrib.MAlpha)
        elif kind=='freeze_opponent':
            crystal=node.attachNewNode(self.virus_core)
            crystal.setScale(.48,.48,.88);crystal.setPos(0,0,.82);crystal.setColor(.74,.94,1.,.42);crystal.setTransparency(TransparencyAttrib.MAlpha)
            for heading in (0,60,120):
                shard=node.attachNewNode(self.beam)
                shard.setScale(.15,.15,1.28);shard.setPos(0,0,.84);shard.setH(heading)
                shard.setColor(.86,.98,1.,.35);shard.setTransparency(TransparencyAttrib.MAlpha)
            ring=self.world.add_ring(node,0,0,.08,major=.88,minor=.08,color=(.84,.97,1.,.78));ring.setTransparency(TransparencyAttrib.MAlpha)
        elif kind=='emp_storm':
            column=node.attachNewNode(self.beam)
            column.setScale(1.05,1.05,1.65);column.setPos(0,0,1.18)
            column.setColor(team[0],team[1],team[2],.18);column.setTransparency(TransparencyAttrib.MAlpha)
            for z,major in ((.26,.72),(.88,1.06),(1.56,.68)):
                ring=self.world.add_ring(node,0,0,z,major=major,minor=.07,color=(.95,.65,1.,.74) if z>.5 else team)
                ring.setTransparency(TransparencyAttrib.MAlpha)
        elif kind=='teleport_portal':
            disc=node.attachNewNode(self.portal_column)
            disc.setScale(1.0,1.0,1.0);disc.setPos(0,0,.10)
            disc.setColor(team[0],team[1],team[2],.18);disc.setTransparency(TransparencyAttrib.MAlpha)
            outer=self.world.add_ring(node,0,0,.16,major=1.05,minor=.10,color=(.52,1.,.96,.86) if event['index'] else (1.,1.,1.,.76))
            inner=self.world.add_ring(node,0,0,.48,major=.72,minor=.06,color=team)
            outer.setTransparency(TransparencyAttrib.MAlpha);inner.setTransparency(TransparencyAttrib.MAlpha)
        elif kind=='paint_drones':
            node.setScale(.82)
            core=node.attachNewNode(self.body);core.setScale(.26);core.setColor(.75,.84,.94,1)
            for heading in (0,90):
                arm=node.attachNewNode(self.arm);arm.setH(heading);arm.setScale(.55,.55,.55);arm.setColor(.18,.22,.30,1)
            for px,py in ((.48,.48),(.48,-.48),(-.48,.48),(-.48,-.48)):
                rotor=node.attachNewNode(self.portal_column);rotor.setScale(.18,.18,.08);rotor.setPos(px,py,.08)
                rotor.setColor(*team)
            ring=self.world.add_ring(node,0,0,.08,major=.58,minor=.05,color=(1,1,1,.55)); ring.setTransparency(TransparencyAttrib.MAlpha)
        elif kind=='hologram_decoys':
            actor,_,_=try_attach_actor(node,owner)
            node.setScale(.66);node.setH(180 if owner==1 else 0)
            if actor is not None: actor.setColorScale(team[0],team[1],team[2],.44)
            halo=self.world.add_ring(node,0,0,.05,major=.56,minor=.05,color=(.85,.75,1.,.56)); halo.setTransparency(TransparencyAttrib.MAlpha)
        elif kind=='giant_robot':
            actor,_,_=try_attach_actor(node,owner)
            node.setScale(1.32);node.setH(180 if owner==1 else 0)
            aura=self.world.add_ring(node,0,0,.10,major=1.18,minor=.10,color=(1.,.92,.55,.84));aura.setTransparency(TransparencyAttrib.MAlpha)
            ring2=self.world.add_ring(node,0,0,.26,major=.92,minor=.06,color=team);ring2.setTransparency(TransparencyAttrib.MAlpha)
        else:  # allies and fallback
            actor,_,_=try_attach_actor(node,owner)
            node.setScale(.70);node.setH(180 if owner==1 else 0)
        self.nodes[event['id']]=(node,actor,kind)
        self._local_clocks[event['id']]=0.

    def _emit_local(self,eid,interval,emit_fn):
        if self.particles is None:
            return
        acc=self._local_clocks.get(eid,0.)+self.dt
        if acc<interval:
            self._local_clocks[eid]=acc
            return
        # support multiple emissions if dt is large
        while acc>=interval:
            emit_fn()
            acc-=interval
        self._local_clocks[eid]=acc

    def update(self,match,dt):
        self.elapsed+=max(0.,dt)
        self.dt=max(0.,dt)
        active=set()
        for ev in match.special_events:
            eid=ev['id'];active.add(eid)
            if eid not in self.nodes:self._build(ev)
            node,actor,kind=self.nodes[eid]
            x,y=match.cell_center(ev['x'],ev['y'])
            remaining=max(0.,ev['delay'])
            duration=max(.01,ev['duration'])
            progress=1.-remaining/duration
            pos=(x,y,.12);direction=(0,0,1)
            if kind=='airstrike':
                distance=max(12.,match.spec.width*match.spec.tile_size*.65)
                pos,direction=jet_flight(x,y,progress,distance,7.5,ev['index'])
                node.setPos(*pos);node.setH(0);node.setR(6*sin(pi*progress))
            elif kind=='missile':
                pos,direction=missile_flight(x,y,progress,1 if ev['owner']==1 else -1)
                node.setPos(*pos);self._orient_z_axis(node,direction)
            elif kind=='meteor_shower':
                phase=(eid%7)*.37
                lateral=1.0-progress
                px=x+cos(phase)*1.10*lateral
                py=y+sin(phase)*.78*lateral
                height=6.6*(1.-progress)+.18
                pos=(px,py,height)
                direction=(x-px,y-py,-6.6)
                node.setPos(*pos);self._orient_z_axis(node,direction)
                team=self._team_color(ev['owner'])
                self._emit_local(eid,.030,lambda p=pos,d=direction,t=team: self._emit_meteor_trail(p,d,t))
            elif kind=='tornado':
                node.setPos(x,y,.12);node.setH((self.elapsed*180+eid*41)%360)
                node.setScale(.90+.08*sin(self.elapsed*7),.90+.08*sin(self.elapsed*7),1.0)
            elif kind=='orbital_laser':
                node.setPos(x,y,0)
                alpha=.08+.50*max(0.,progress-.60)/.40
                for child in node.getChildren(): child.setColorScale(1,1,1,.35 if progress>.75 else alpha)
            elif kind=='dome':
                node.setPos(x,y,0);node.setScale(1.0+.02*sin(self.elapsed*5),1.0+.02*sin(self.elapsed*5),1.0)
            elif kind=='reclaim_wave':
                node.setPos(x,y,0);scale=1.0+progress*max(1,5-ev['steps'])*1.1;node.setScale(scale,scale,1.0)
            elif kind=='color_virus':
                node.setPos(x,y,0);node.setH((self.elapsed*160+eid*27)%360)
                node.setScale(.95+.08*sin(self.elapsed*5.5),.95+.08*sin(self.elapsed*5.5),1.0)
            elif kind=='freeze_opponent':
                node.setPos(x,y,0);node.setH((self.elapsed*50+eid*19)%360)
                node.setScale(1.0+.05*sin(self.elapsed*7.5),1.0+.05*sin(self.elapsed*7.5),1.0)
            elif kind=='emp_storm':
                node.setPos(x,y,0);node.setH((self.elapsed*220+eid*33)%360)
                node.setScale(1.0+.06*sin(self.elapsed*6.2),1.0+.06*sin(self.elapsed*6.2),1.0)
            elif kind=='teleport_portal':
                node.setPos(x,y,0);surge=.88+progress*.55;node.setScale(surge,surge,1.0);node.setH((self.elapsed*210+eid*21)%360)
            elif kind=='paint_drones':
                bob=.52+.08*sin(self.elapsed*8+eid)
                orbit=.06*sin(self.elapsed*3+eid*.17)
                now=node.getPos();factor=min(1.,max(.05,dt*8.5))
                node.setPos(now.getX()+(x+orbit-now.getX())*factor,now.getY()+(y-orbit-now.getY())*factor,bob)
                node.setH((self.elapsed*160+eid*41)%360)
                self._emit_local(eid,.055,lambda n=node,t=self._team_color(ev['owner']): self._emit_drone_spray(n,t))
            elif kind=='hologram_decoys':
                bob=.18+.04*sin(self.elapsed*7+eid)
                orbit=.18*sin(self.elapsed*3.5+eid*.9)
                now=node.getPos();factor=min(1.,max(.05,dt*9.))
                node.setPos(now.getX()+(x+orbit-now.getX())*factor,now.getY()+(y-orbit-now.getY())*factor,bob)
                node.setColorScale(1,1,1,.38+.16*sin(self.elapsed*8))
                self._emit_local(eid,.080,lambda n=node,t=self._team_color(ev['owner']): self._emit_hologram_glimmer(n,t))
            elif kind=='giant_robot':
                now=node.getPos();factor=min(1.,max(.05,dt*4.5))
                node.setPos(now.getX()+(x-now.getX())*factor,now.getY()+(y-now.getY())*factor,.12)
                node.setScale(1.30+.04*sin(self.elapsed*6),1.30+.04*sin(self.elapsed*6),1.32)
                self._emit_local(eid,.10,lambda n=node,t=self._team_color(ev['owner']): self._emit_robot_stomp(n,t))
            else:  # allies
                now=node.getPos();factor=min(1.,max(.05,dt*9.))
                node.setPos(now.getX()+(x-now.getX())*factor,now.getY()+(y-now.getY())*factor,.12)
            if kind in ('airstrike','missile') and self.particles and dt>0 and not match.paused:
                previous=self._trail_previous.get(eid,pos)
                self.particles.flight_emitter(kind,previous,pos,direction,ev['owner'],dt,ev['index'],source_id=eid)
                self._trail_previous[eid]=pos
        for gone in tuple(set(self.nodes)-active):
            self._trail_previous.pop(gone,None)
            self._local_clocks.pop(gone,None)
            node,actor,old_kind=self.nodes.pop(gone)
            if self.particles and old_kind in ('missile','airstrike'):
                self.particles.forget_flight_emitter(old_kind,gone)
            if actor is not None:actor.cleanup()
            node.removeNode()

    def _emit_meteor_trail(self,pos,direction,team):
        trail=(-direction[0],-direction[1],-direction[2])
        mag=max(.001,(trail[0]**2+trail[1]**2+trail[2]**2)**.5)
        trail=(trail[0]/mag,trail[1]/mag,trail[2]/mag)
        x,y,z=pos
        self.particles.emit(x,y,z,(1.,.82,.35,.95),(trail[0]*4.0,trail[1]*4.0,trail[2]*4.0),life=.28,size=.34,gravity=0.,kind='plume',slot='flame')
        self.particles.emit(x,y,z,(.42,.42,.46,.82),(trail[0]*1.5,trail[1]*1.5,1.0),life=.92,size=.44,gravity=0.,kind='smoke',slot='smoke')
        self.particles.emit(x,y,z,team,(trail[0]*2.4,trail[1]*2.4,trail[2]*2.0),life=.42,size=.16,gravity=1.5,kind='ember',slot='spark')

    def _emit_drone_spray(self,node,team):
        pos=node.getPos(self.world.root)
        for sx,sy in ((.18,.14),(-.18,.14),(.18,-.14),(-.18,-.14)):
            self.particles.emit(pos.x+sx,pos.y+sy,pos.z-.05,team,(sx*.8,sy*.8,-1.2),life=.42,size=.22,gravity=.45,kind='mist',slot='claim')
        self.particles.emit(pos.x,pos.y,pos.z+.05,(1,1,1,.72),(0,0,.10),life=.22,size=.10,gravity=0.,kind='glow',slot='claim')

    def _emit_hologram_glimmer(self,node,team):
        pos=node.getPos(self.world.root)
        ghost=(max(team[0],.78),max(team[1],.72),1.,.72)
        self.particles.emit(pos.x,pos.y,pos.z+.85,ghost,(0,0,.18),life=.55,size=.24,gravity=0.,kind='mist',slot='smoke')
        self.particles.emit(pos.x+sin(self.elapsed*6)*.18,pos.y+cos(self.elapsed*5)*.18,pos.z+.32,ghost,(0,0,.12),life=.35,size=.11,gravity=0.,kind='spark',slot='spark')

    def _emit_robot_stomp(self,node,team):
        pos=node.getPos(self.world.root)
        for offs in ((.36,.24),(-.36,.24),(.36,-.24),(-.36,-.24)):
            self.particles.emit(pos.x+offs[0],pos.y+offs[1],.10,(.42,.42,.44,.82),(offs[0]*.8,offs[1]*.8,1.0),life=.75,size=.38,gravity=0.,kind='smoke',slot='smoke')
        self.particles.emit(pos.x,pos.y,1.22,(1.,.84,.38,.95),(0,0,.2),life=.38,size=.26,gravity=0.,kind='ember',slot='spark')
        self.particles._shock(pos.x,pos.y,team,major=.76,lifetime=.26)

    @staticmethod
    def _orient_z_axis(node,direction):
        wanted=Vec3(*direction)
        if wanted.lengthSquared()<1e-10:return
        wanted.normalize();up=Vec3(0,0,1);axis=up.cross(wanted)
        dot=max(-1.,min(1.,up.dot(wanted)));angle=degrees(atan2(axis.length(),dot))
        if axis.lengthSquared()<1e-10:axis=Vec3(1,0,0)
        else:axis.normalize()
        quat=Quat();quat.setFromAxisAngle(angle,axis);node.setQuat(quat)

    def clear(self):
        for node,actor,_ in self.nodes.values():
            if actor is not None:actor.cleanup()
            node.removeNode()
        self.nodes.clear();self._trail_previous.clear();self._local_clocks.clear();self.root.removeNode()
