"""Capped, GPU-friendly paint fireworks, streaks and arena ambient particles.

Quads face the camera and share one texture/mesh; no particle engine plugin or
runtime download is needed. All lifetimes are bounded and the pool is recycled.
"""
from __future__ import annotations
import math
import random
from panda3d.core import CardMaker, TransparencyAttrib
from game.ui.textures import ui_texture
from game.effects.presets import fx_budget, particle_velocity, fade
from game.effects.particle_settings import ParticleLibrary, ParticleStyle

TEAMS={1:(.12,.76,1.,1.),2:(1.,.45,.075,1.)}

class PaintFX:
    def __init__(self,scene,ambient=True):
        self.scene=scene
        self.root=scene.root.attachNewNode('pooled_visual_particles')
        self.budget=fx_budget(str(scene.base.game_settings.get('graphics_quality','balanced')))
        self.profiles=getattr(scene.spec,'particle_profiles',ParticleLibrary())
        self.ambient=bool(ambient)
        self.rng=random.Random(417)
        self.particles=[]
        self.free=[]
        self.shockwaves=[]
        self.trail_cooldown={1:0.,2:0.}
        self.ambient_clock=0.
        self.victory_timer=0.
        self.flight_clock={}  # fractional emissions per active 3D vehicle
        self.flight_counter={}  # stable sequence across rendered frames
        cm=CardMaker('soft_paint_particle')
        cm.setFrame(-.5,.5,-.5,.5)
        self.template=cm.generate()
        self.texture=ui_texture('textures','glow_particle.png')
        self.smoke_texture=ui_texture('textures','soft_smoke.png')
        self.fire_texture=ui_texture('textures','bomb_flame.png')
        self.spark_texture=ui_texture('textures','spark.png')
        # Original particles remain available for old scenes; new cinematic
        # emitters use handmade feathered RGBA atlases, not solid discs.
        self.cinematic_smoke=ui_texture('textures','cinematic_smoke.png')
        self.rocket_plume=ui_texture('textures','rocket_plume.png')
        self.ember_texture=ui_texture('textures','ember_glow.png')
        self.paint_mist=ui_texture('textures','paint_mist.png')

    def _sprite(self):
        if self.free:
            node=self.free.pop()
        else:
            node=self.root.attachNewNode(self.template)
            node.setBillboardPointEye()
            node.setTexture(self.texture,1)
            node.setLightOff()
            node.setTransparency(TransparencyAttrib.MAlpha)
            node.setDepthWrite(False)
            node.setBin('transparent',10)
        node.show()
        return node

    def emit(self,x,y,z,color,velocity,life=.8,size=.35,gravity=9.0,kind='glow',slot=None,group=None):
        if len(self.particles)>=self.budget.sprites:
            return False
        styles=[self.profiles.get(name) for name in (group,slot) if name]
        if any(style.density==0 for style in styles):return False
        for style in styles:
            color=style.tint_color(color)
            velocity=style.velocity(velocity)
            life*=style.lifetime
            size*=style.size
            gravity*=style.gravity
        life=max(.05,min(4.0,life))
        size=max(.015,min(3.0,size))
        node=self._sprite()
        node.setColorScale(1,1,1,1)
        node.setTexture(self.cinematic_smoke if kind=='smoke' else
                        self.rocket_plume if kind=='plume' else
                        self.ember_texture if kind=='ember' else
                        self.paint_mist if kind=='mist' else
                        self.fire_texture if kind=='flame' else
                        self.spark_texture if kind=='spark' else self.texture,1)
        node.setPos(x,y,z)
        node.setScale(size)
        node.setColor(*color)
        self.particles.append([node,x,y,z,*velocity,float(life),0.,size,color,float(gravity),kind])
        return True

    def _shock(self,x,y,color,major=.52,lifetime=.46):
        if len(self.shockwaves)>=self.budget.shocks:return
        ring=self.scene.add_ring(self.root,x,y,.68,major=major,minor=.056,color=color)
        ring.setLightOff();ring.setTransparency(TransparencyAttrib.MAlpha)
        ring.setDepthWrite(False)
        self.shockwaves.append([ring,0.,lifetime])

    def burst(self,x,y,owner):
        """Four styles: ejecta spray, bright core, two shock rings, floating dust."""
        color=TEAMS.get(owner,TEAMS[1])
        self._shock(x,y,color)
        if self.rng.random()<.35:self._shock(x,y,(1,1,1,.75),.38,.32)
        for i in range(self.profiles.get('claim').particle_count(self.budget.claim_count,self.budget.sprites)):
            theta=self.rng.random()*math.tau
            speed=self.rng.uniform(1.7,5.7)
            v=particle_velocity(theta,speed,self.rng.uniform(1.5,4.5))
            mixed=(min(1,color[0]+self.rng.uniform(0,.35)),
                   min(1,color[1]+self.rng.uniform(0,.24)),
                   min(1,color[2]+self.rng.uniform(0,.31)),1.)
            self.emit(x,y,.57,mixed,v,life=self.rng.uniform(.48,.92),
                      size=self.rng.uniform(.17,.42),kind='mist',slot='claim')

    def explosion(self,x,y,owner,radius=2.6):
        """Showpiece explosion for special abilities and match-ending celebration."""
        color=TEAMS.get(owner,TEAMS[1]);self._shock(x,y,color,.78,.75)
        self._shock(x,y,(1,1,1,.85),.52,.55)
        for _ in range(self.profiles.get('blast').particle_count(self.budget.explosion_count,self.budget.sprites)):
            theta=self.rng.uniform(0,math.tau)
            speed=self.rng.uniform(3.8,8.)*min(1.5,max(.45,radius/2.6))
            palette=color if self.rng.random()<.70 else (1.,.93,.74,1.)
            self.emit(x,y,.8,palette,particle_velocity(theta,speed,self.rng.uniform(1.5,8.)),
                      life=self.rng.uniform(.60,1.35),size=self.rng.uniform(.20,.67),gravity=7.8,kind='mist',slot='blast')

    def grenade_detonation(self,x,y,owner,radius=4.0):
        """Multi-stage painterly fireball: hot core, ember sparks, expanding smoke.

        Deterministic budget is maintained by emit(); no uncontrolled particle
        creation and no particle can affect damage or network simulation.
        """
        from math import tau, cos, sin
        color=TEAMS.get(owner,TEAMS[1])
        self._shock(x,y,(1.,.9,.52,.98),min(radius*.65,1.4),.72)
        self._shock(x,y,color,min(radius*.50,1.0),.9)
        budget=self.profiles.get('grenade').particle_count(
            min(self.budget.explosion_count+18,64),self.budget.sprites)
        for index in range(budget):
            angle=self.rng.random()*tau
            if index%4==0:
                # Gray puffs rise after the flash and lose vertical speed.
                smoke=(.25,.28,.35,.85)
                vel=(cos(angle)*self.rng.uniform(.3,1.8),
                     sin(angle)*self.rng.uniform(.3,1.8),self.rng.uniform(1.5,3.5))
                self.emit(x,y,.95,smoke,vel,life=self.rng.uniform(1.1,1.8),
                          size=self.rng.uniform(.43,.91),gravity=.55,kind='smoke',slot='smoke',group='grenade')
            elif index%3==0:
                vel=particle_velocity(angle,self.rng.uniform(4,9),self.rng.uniform(2,7))
                self.emit(x,y,.85,(1.,.81,.28,1.),vel,life=self.rng.uniform(.35,.85),
                          size=self.rng.uniform(.11,.23),gravity=8.,kind='spark',slot='spark',group='grenade')
            else:
                vel=particle_velocity(angle,self.rng.uniform(.8,4.5),self.rng.uniform(2,5))
                self.emit(x,y,.75,(1.,.50,.14,1.),vel,life=self.rng.uniform(.35,.70),
                          size=self.rng.uniform(.32,.68),gravity=3.,kind='flame',slot='flame',group='grenade')

    def power_show(self,x,y,owner,ability):
        """Bounded particle signatures: distinct palette/velocity for each power."""
        base=TEAMS.get(owner,TEAMS[1])
        if ability=='spray':
            self._shock(x,y,base,.42,.34)
            count=min(12,self.budget.claim_count+5)
            for index in range(count):
                angle=self.rng.uniform(0,math.tau)
                self.emit(x,y,.85,base,
                          particle_velocity(angle,self.rng.uniform(3,7),self.rng.uniform(2,4)),
                          life=.5,size=.22)
        elif ability=='shield':
            self._shock(x,y,(.65,.96,1.,1.),1.04,1.05)
            self._shock(x,y,base,.83,.95)
            for index in range(10):
                angle=index*math.tau/10
                self.emit(x+math.cos(angle)*.63,y+math.sin(angle)*.63,1.05,
                          (.70,.94,1.,1.),(0,0,.75),life=.85,size=.22,gravity=0.)
        elif ability=='speed':
            self._shock(x,y,(1.,.9,.25,1.),.78,.48)
            for index in range(10):
                angle=index*math.tau/10
                self.emit(x,y,.73,(1.,.9,.29,1.),
                          particle_velocity(angle,3.5,1.1),life=.35,size=.25,gravity=0.)
        elif ability=='trap':
            self._shock(x,y,(.95,.22,.95,1.),.55,.52)
            for index in range(9):
                angle=index*math.tau/9
                self.emit(x,y,.70,(.98,.20,.94,1.),
                          particle_velocity(angle,1.8,.70),life=.65,size=.22,gravity=0.)
        elif ability=='chain':
            self.explosion(x,y,owner,radius=3.4)
            self._shock(x,y,(1.,.95,.43,1.),1.15,.9)
        elif ability in ('airstrike','missile','allies','tornado','orbital_laser','dome','reclaim_wave','color_virus','freeze_opponent','emp_storm','teleport_portal','meteor_shower','paint_drones','hologram_decoys','giant_robot'):
            # Signatures also play at the summoner while world-space trails
            # and impacts are emitted by SpecialPowerVisuals.
            pulse={'tornado':1.35,'orbital_laser':1.28,'dome':1.05,'reclaim_wave':1.18,'color_virus':1.16,'freeze_opponent':1.14,'emp_storm':1.22,'teleport_portal':1.17,'meteor_shower':1.26,'paint_drones':1.10,'hologram_decoys':1.11,'giant_robot':1.34}.get(ability,1.12)
            if ability=='color_virus': base=(.34,1.,.50,1.)
            elif ability=='freeze_opponent': base=(.68,.92,1.,1.)
            elif ability=='emp_storm': base=(.92,.55,1.,1.)
            elif ability=='teleport_portal': base=(.56,1.,.96,1.)
            elif ability=='meteor_shower': base=(1.,.58,.22,1.)
            elif ability=='paint_drones': base=(.42,.96,1.,1.)
            elif ability=='hologram_decoys': base=(.88,.74,1.,1.)
            elif ability=='giant_robot': base=(1.,.80,.34,1.)
            self._shock(x,y,base,pulse,.92 if ability in ('tornado','orbital_laser','emp_storm') else .84)
            for i in range(min(22,self.budget.claim_count+7)):
                theta=self.rng.uniform(0,math.tau)
                speed=self.rng.uniform(2.,5.2)
                kind='mist';size=.34;gravity=3.;color=base
                if ability=='orbital_laser':kind='spark';color=(1.,.92,.58,1.);gravity=6.;size=.21
                elif ability=='dome':kind='smoke';color=(.80,.94,1.,.74);gravity=0.;size=.28
                elif ability=='tornado':kind='mist';size=.39
                elif ability=='freeze_opponent':kind='spark';color=(.74,.95,1.,1.);gravity=5.;size=.23
                elif ability=='emp_storm':kind='spark';color=(.93,.64,1.,1.);gravity=5.;size=.20
                elif ability=='teleport_portal':kind='mist';color=(.56,1.,.96,.95);gravity=0.;size=.30
                elif ability=='color_virus':kind='mist';color=(.34,1.,.50,.94);gravity=.8;size=.28
                elif ability=='meteor_shower':kind='spark';color=(1.,.62,.24,1.);gravity=8.;size=.26
                elif ability=='paint_drones':kind='mist';color=(.42,.96,1.,.92);gravity=0.;size=.20
                elif ability=='hologram_decoys':kind='mist';color=(.90,.74,1.,.90);gravity=0.;size=.24
                elif ability=='giant_robot':kind='spark';color=(1.,.84,.40,1.);gravity=6.;size=.30
                self.emit(x,y,.72,color,
                    particle_velocity(theta,speed,self.rng.uniform(1.3,4.5)),
                    life=self.rng.uniform(.6,1.1),size=size,gravity=gravity,
                    kind=kind,slot='claim')

    def flight_emitter(self,kind,previous,current,direction,owner,dt,index=0,source_id=None):
        """Continuous *real-time* particle emission interpolated along 3D paths.

        Smoke plumes, glowing exhaust, hot embers and aircraft vapor each have
        independent motion, gravity, lifetime and alpha. The emitters reuse the
        same bounded GPU sprite pool and optional map-level particle profiles.
        This is a live particle simulation, not a static cone fixed to the ship.
        """
        if kind not in ('missile','airstrike') or dt<=0:return
        key=(kind,source_id if source_id is not None else (owner,index))
        rate=44 if kind=='missile' else 16
        accumulated=self.flight_clock.get(key,0.)+min(.1,dt)*rate
        count=min(6,int(accumulated))
        self.flight_clock[key]=min(1.,accumulated-count)
        if not count:return
        serial=self.flight_counter.get(key,0)
        self.flight_counter[key]=serial+count
        trail=(-direction[0],-direction[1],-direction[2])
        team=TEAMS.get(owner,TEAMS[1])
        for k in range(count):
            ordinal=serial+k
            factor=(k+.45)/count
            x=previous[0]+(current[0]-previous[0])*factor
            y=previous[1]+(current[1]-previous[1])*factor
            z=previous[2]+(current[2]-previous[2])*factor
            scatter=lambda scale:self.rng.uniform(-scale,scale)
            if kind=='missile':
                # The nozzle is behind the missile's Z-nosed body.
                x-=direction[0]*1.05;y-=direction[1]*1.05;z-=direction[2]*1.05
                mode=ordinal%4
                if mode==0:  # expanding turbulent grey smoke, drifts upwards
                    self.emit(x,y,z,(.66,.69,.76,.82),
                        (trail[0]*1.8+scatter(.5),trail[1]*1.8+scatter(.5),
                         trail[2]*.9+1.2+scatter(.35)),
                        life=self.rng.uniform(.9,1.55),size=.48,gravity=0.,
                        kind='smoke',slot='smoke')
                elif mode==3:  # short-lived flying metal embers
                    self.emit(x,y,z,(1.,.67,.20,1.),
                        (trail[0]*3+scatter(1.),trail[1]*3+scatter(1.),
                         trail[2]*3+scatter(1.)),
                        life=.32,size=.17,gravity=2.,kind='ember',slot='spark')
                else:  # bright turbulent rocket fire
                    self.emit(x,y,z,(1.,.83,.38,.96),
                        (trail[0]*4.+scatter(.4),trail[1]*4.+scatter(.4),
                         trail[2]*4.+scatter(.4)),
                        life=.34,size=.38,gravity=0.,kind='plume',slot='flame')
            else:
                # Two nozzle vapor contrails with team-coloured intermittent
                # paint mist; visually follows jet motion, not the camera.
                side=-1 if ordinal%2 else 1
                self.emit(x-1.1,y+side*.63,z-.12,
                    (.73,.83,.94,.58) if ordinal%4 else team,
                    (trail[0]*.55+scatter(.22),scatter(.12),-.17),
                    life=1.25,size=.34,gravity=0.,
                    kind='smoke' if ordinal%4 else 'mist',slot='smoke')

    def forget_flight_emitter(self,kind,source_id):
        self.flight_clock.pop((kind,source_id),None)
        self.flight_counter.pop((kind,source_id),None)

    def special_impact(self,x,y,owner,kind):
        """Material-rich paint + spark + smoke impact, never affects hit logic."""
        radius=3.7 if kind in ('missile','meteor_shower') else 3.0 if kind in ('orbital_laser','emp_storm','giant_robot') else 2.3
        palette={'color_virus':(.38,1.,.48,.95),'freeze_opponent':(.76,.96,1.,.95),'emp_storm':(.94,.60,1.,.95),'teleport_portal':(.50,1.,.96,.95),'meteor_shower':(1.,.56,.20,.95),'paint_drones':(.42,.96,1.,.95),'hologram_decoys':(.88,.72,1.,.95),'giant_robot':(1.,.82,.34,.95)}
        shock=palette.get(kind,(1.,.91,.62,.92))
        self.explosion(x,y,owner,radius=radius)
        self._shock(x,y,shock,1.2 if kind in ('missile','emp_storm') else 1.05 if kind in ('meteor_shower','giant_robot') else .86,.58)
        count=min(60,self.budget.explosion_count+4)
        for index in range(count):
            theta=self.rng.random()*math.tau
            vx=math.cos(theta);vy=math.sin(theta)
            if index%5==0:
                smoke=(.47,.48,.53,.78) if kind!='hologram_decoys' else (.60,.56,.74,.50)
                self.emit(x,y,.8,smoke,
                    (vx*self.rng.uniform(.3,1.6),vy*self.rng.uniform(.3,1.6),
                     self.rng.uniform(.8,2.7)),
                    life=self.rng.uniform(.8,1.65),size=.53,
                    gravity=0.,kind='smoke',slot='smoke')
            elif index%3==0:
                ember=(1.,.77,.37,1.) if kind!='hologram_decoys' else (.86,.74,1.,1.)
                self.emit(x,y,.9,ember,
                    (vx*5.5,vy*5.5,self.rng.uniform(2.,5.)),
                    life=.58,size=.16 if kind!='giant_robot' else .22,gravity=7.,kind='ember',slot='spark')
            else:
                color=TEAMS.get(owner,TEAMS[1])
                if kind=='meteor_shower':
                    color=(1.,self.rng.uniform(.46,.72),self.rng.uniform(.18,.30),1.)
                elif kind=='paint_drones':
                    color=(.42,self.rng.uniform(.82,1.),1.,1.)
                elif kind=='hologram_decoys':
                    color=(.86,.74,1.,1.)
                elif kind=='giant_robot':
                    color=(1.,.78,.30,1.)
                self.emit(x,y,.7,color,(vx*3.5,vy*3.5,self.rng.uniform(1.,4.)),
                    life=.67,size=.40,gravity=4.,kind='mist',slot='blast')
        if kind=='meteor_shower':
            for _ in range(18):
                theta=self.rng.random()*math.tau
                self.emit(x,y,.95,(1.,.68,.24,1.),particle_velocity(theta,self.rng.uniform(4.6,8.8),self.rng.uniform(3.0,6.2)),life=self.rng.uniform(.42,.76),size=self.rng.uniform(.16,.30),gravity=8.0,kind='spark',slot='spark')
                self.emit(x,y,.85,(1.,.40,.18,.94),particle_velocity(theta,self.rng.uniform(1.0,3.4),self.rng.uniform(1.8,4.0)),life=self.rng.uniform(.34,.62),size=self.rng.uniform(.32,.58),gravity=2.6,kind='flame',slot='flame')
        elif kind=='paint_drones':
            for _ in range(20):
                theta=self.rng.random()*math.tau
                self.emit(x,y,.72,shock,particle_velocity(theta,self.rng.uniform(2.0,4.2),self.rng.uniform(.6,2.0)),life=self.rng.uniform(.65,1.0),size=self.rng.uniform(.18,.36),gravity=.25,kind='mist',slot='claim')
        elif kind=='hologram_decoys':
            for _ in range(16):
                theta=self.rng.random()*math.tau
                self.emit(x,y,.92,(.90,.76,1.,.90),particle_velocity(theta,self.rng.uniform(.5,2.2),self.rng.uniform(.2,1.2)),life=self.rng.uniform(.55,.90),size=self.rng.uniform(.16,.26),gravity=0.,kind='mist',slot='smoke')
                self.emit(x,y,.64,(.84,.76,1.,1.),particle_velocity(theta,self.rng.uniform(1.8,3.8),self.rng.uniform(.8,2.2)),life=self.rng.uniform(.30,.52),size=self.rng.uniform(.10,.18),gravity=0.,kind='spark',slot='spark')
        elif kind=='giant_robot':
            self._shock(x,y,(1.,.86,.42,.96),1.28,.62)
            for _ in range(24):
                theta=self.rng.random()*math.tau
                self.emit(x,y,.20,(.42,.42,.46,.84),particle_velocity(theta,self.rng.uniform(.6,2.5),self.rng.uniform(1.0,2.4)),life=self.rng.uniform(.75,1.15),size=self.rng.uniform(.30,.56),gravity=0.,kind='smoke',slot='smoke')
                self.emit(x,y,1.05,(1.,.85,.38,1.),particle_velocity(theta,self.rng.uniform(3.5,6.2),self.rng.uniform(2.0,4.5)),life=self.rng.uniform(.34,.58),size=self.rng.uniform(.14,.24),gravity=8.,kind='ember',slot='spark')

    def hazard_impact(self,x,y):
        """Distinct amber/coral radial blast for survival waves; budget-limited."""
        self._shock(x,y,(1.,.55,.10,1.),.65,.54)
        self._shock(x,y,(1.,.22,.38,1.),.42,.42)
        for _ in range(min(self.budget.claim_count+4,20)):
            theta=self.rng.uniform(0,math.tau)
            color=(1.,self.rng.uniform(.20,.78),self.rng.uniform(.08,.20),1.)
            self.emit(x,y,.75,color,
                      particle_velocity(theta,self.rng.uniform(2.4,6.4),self.rng.uniform(2.,6.)),
                      life=self.rng.uniform(.5,.9),size=self.rng.uniform(.20,.46),gravity=8.)

    def trail(self,number,x,y,dt):
        self.trail_cooldown[number]=max(0.,self.trail_cooldown[number]-dt)
        if self.trail_cooldown[number]>0:return
        self.trail_cooldown[number]=.095
        color=TEAMS.get(number,TEAMS[1])
        for j in (-1,1):
            self.emit(x+j*.16,y,.55,color,
                      (self.rng.uniform(-.3,.3),self.rng.uniform(-.3,.3),.75),
                      life=.37,size=.22,gravity=.3)

    def celebrate(self,owner):
        """Celebrate the winning side with bounded firework bursts."""
        for x,y in ((-self.scene.W*.21,0.),(0.,self.scene.H*.20),
                    (self.scene.W*.21,-self.scene.H*.1)):
            self.explosion(x,y,owner)

    def _ambient(self,dt):
        if not self.ambient or not self.budget.fountains:return
        self.ambient_clock+=dt
        if self.ambient_clock<.10:return
        self.ambient_clock=0.
        for sign in (-1,1):
            x=sign*(self.scene.W/2+1.6)
            y=self.rng.uniform(-self.scene.H*.35,self.scene.H*.35)
            color=(.15,.91,1.,.65) if self.scene.theme.key=='neon_city' else (.75,.99,1.,.5)
            self.emit(x,y,-1.5,color,
                      (self.rng.uniform(-.3,.3),self.rng.uniform(-.3,.3),self.rng.uniform(.6,1.4)),
                      life=self.rng.uniform(.9,1.7),size=self.rng.uniform(.08,.20),gravity=0.)

    def update(self,dt):
        dt=max(0.,min(dt,.1)); self._ambient(dt)
        waves=[]
        for ring,age,duration in self.shockwaves:
            age+=dt
            if age>=duration:
                ring.removeNode();continue
            ring.setScale(1+age*4.,1+age*4.,1.)
            ring.setColorScale(1,1,1,fade(age,duration))
            waves.append([ring,age,duration])
        self.shockwaves=waves
        active=[]
        for p in self.particles:
            node,x,y,z,vx,vy,vz,life,age,size,color,gravity,kind=p
            age+=dt
            if age>=life:
                node.hide()
                self.free.append(node)
                continue
            # Damped horizontal motion, gravity and smooth particle fade.
            damp=max(0,1-dt*.64)
            vx*=damp;vy*=damp;vz-=gravity*dt
            x+=vx*dt;y+=vy*dt;z+=vz*dt
            node.setPos(x,y,max(-2.1,z))
            # Billowing plumes expand with age while hot sparks and paint
            # droplets contract; transparency follows a smooth envelope.
            node.setScale(size*(.75+1.5*age/life) if kind=='smoke' else
                          size*(.55+.45*fade(age,life)))
            node.setColorScale(1,1,1,fade(age,life))
            active.append([node,x,y,z,vx,vy,vz,life,age,size,color,gravity,kind])
        self.particles=active

    def clear(self):
        self.particles.clear();self.free.clear();self.shockwaves.clear();self.flight_clock.clear();self.flight_counter.clear()
        self.root.removeNode()
