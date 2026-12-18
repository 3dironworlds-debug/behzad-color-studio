"""Deterministic rules, no rendering or Panda3D dependencies.

Players can capture, re-capture, collide with obstacles, and win by tile control.
This is intentionally independent of the eventual LAN transport and level editor.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Literal
from math import hypot
from game.territory.themes import get_theme
from game.territory.water_settings import WaterSettings
from game.territory.scene_settings import SceneSettings
from game.core.powers import PowerSettings, ABILITIES, COOLDOWNS
from game.core.modes import MatchRules
from game.core.grenade import GrenadeSettings, landing_cell, damage_at
from game.core.decor import DecorTransform, SceneLayer, parse_layers
from game.territory.material_settings import MaterialLibrary
from game.effects.particle_settings import ParticleLibrary
from game.territory.terrain import TerrainSettings
from game.physics.world import PhysicsSettings, PhysicsWorld
from game.logic.graph import VisualGraph
from game.ai.settings import AISettings
from game.territory.cinematic_settings import CinematicSettings
from game.core.interactions import INTERACTIVE_KINDS, INTERACTIVE_COOLDOWNS, SPEED_PAD_DURATION, valid_interactive_cells
from collections import deque
from math import sin, cos, radians

Owner = Literal[0,1,2]

@dataclass(frozen=True)
class ArenaSpec:
    width: int = 14
    height: int = 10
    tile_size: float = 1.9
    duration: float = 180.0
    player_speed: float = 6.2
    blocked: tuple[tuple[int,int], ...] = ()
    spawns: tuple[tuple[int,int], tuple[int,int]] = ((1,4),(12,5))
    title: str = 'جزیره رنگ‌ها'
    objects: tuple[tuple[int,int,str], ...] = ()
    object_visuals: tuple[DecorTransform, ...] = ()
    scene_layers: tuple[SceneLayer, ...] = field(default_factory=lambda:parse_layers(None))
    terrain: TerrainSettings = field(default_factory=TerrainSettings)
    materials: MaterialLibrary = field(default_factory=MaterialLibrary)
    particle_profiles: ParticleLibrary = field(default_factory=ParticleLibrary)
    physics: PhysicsSettings = field(default_factory=PhysicsSettings)
    visual_logic: VisualGraph = field(default_factory=VisualGraph)
    ai_settings: AISettings = field(default_factory=AISettings)
    theme: str = 'sky_island'
    water_enabled: bool = True
    water_settings: WaterSettings = field(default_factory=WaterSettings)
    scene_settings: SceneSettings = field(default_factory=SceneSettings)
    cinematic_settings: CinematicSettings = field(default_factory=CinematicSettings)
    particles_enabled: bool = True
    color_bomb_enabled: bool = True
    powers: PowerSettings = field(default_factory=PowerSettings)
    bonus_cells: tuple[tuple[int,int], ...] = ()
    interactive_cells: tuple[tuple[int,int,str], ...] = ()
    match_rules: MatchRules = field(default_factory=MatchRules)
    grenade: GrenadeSettings = field(default_factory=GrenadeSettings)

    def validate(self) -> None:
        if not isinstance(self.physics, PhysicsSettings):raise ValueError("Invalid physics settings")
        self.physics.validate(self.width,self.height,self.blocked,self.spawns)
        if not isinstance(self.visual_logic,VisualGraph):raise ValueError("Invalid visual logic")
        VisualGraph.from_dict(self.visual_logic.to_dict())
        if not isinstance(self.ai_settings,AISettings):raise ValueError("Invalid AI settings")
        AISettings.from_dict(self.ai_settings.to_dict(),self.width,self.height,self.blocked)
        get_theme(self.theme)
        if not isinstance(self.materials,MaterialLibrary):raise ValueError("Material data not validated")
        MaterialLibrary.from_dict(self.materials.to_dict())
        if not isinstance(self.particle_profiles,ParticleLibrary):raise ValueError("Particle data not validated")
        ParticleLibrary.from_dict(self.particle_profiles.to_dict())
        if not isinstance(self.terrain,TerrainSettings):raise ValueError("Terrain data not validated")
        TerrainSettings.from_dict(self.terrain.to_dict(),self.width,self.height)
        if not isinstance(self.grenade,GrenadeSettings):raise ValueError("Invalid grenade settings")
        self.grenade.validate()
        if not isinstance(self.match_rules, MatchRules):raise ValueError("Invalid match rules")
        self.match_rules.validate()
        if self.match_rules.victory_mode=="score" and self.match_rules.score_target>(self.width*self.height-len(self.blocked)+
                (len(self.bonus_cells) if self.powers.double_score else 0)):
            raise ValueError("Score target cannot exceed maximum possible score")
        if not isinstance(self.powers,PowerSettings):raise ValueError("Invalid power settings")
        self.powers.validate()
        if len(set(self.bonus_cells))!=len(self.bonus_cells):raise ValueError("Duplicate bonus cell")
        for cell in self.bonus_cells:
            if len(cell)!=2 or any(type(v) is not int for v in cell) or not (0<=cell[0]<self.width and 0<=cell[1]<self.height):
                raise ValueError("Invalid bonus cell")
            if cell in self.blocked:raise ValueError("Bonus cell cannot be blocked")
        if not isinstance(self.scene_settings,SceneSettings):
            raise ValueError("Scene settings not validated")
        if not isinstance(self.cinematic_settings,CinematicSettings):
            raise ValueError("Cinematic settings not validated")
        CinematicSettings.from_dict(self.cinematic_settings.to_dict())
        if not isinstance(self.water_settings,WaterSettings):
            raise ValueError("Water settings not validated")
        if (type(self.water_enabled) is not bool or type(self.particles_enabled) is not bool
            or type(self.color_bomb_enabled) is not bool):
            raise ValueError("Effects flags must be boolean")
        if not 8 <= self.width <= 40 or not 6 <= self.height <= 40:
            raise ValueError('Invalid arena dimensions')
        if not 0.5 <= self.tile_size <= 5.0:
            raise ValueError('Invalid tile size')
        if not 15 <= self.duration <= 1800:
            raise ValueError('Invalid duration')
        if not 0.5 <= self.player_speed <= 20:
            raise ValueError('Invalid player speed')
        for pt in (*self.blocked,*self.spawns):
            if len(pt) != 2 or not (0 <= pt[0] < self.width and 0 <= pt[1] < self.height):
                raise ValueError(f'Cell out of bounds: {pt}')
        if self.spawns[0] == self.spawns[1] or any(p in self.blocked for p in self.spawns):
            raise ValueError('Spawn points must be distinct, walkable tiles')
        if len(set(self.blocked)) != len(self.blocked):
            raise ValueError('Duplicated obstacle')
        if not 1 <= len(self.scene_layers) <= 12 or len({l.name for l in self.scene_layers}) != len(self.scene_layers):
            raise ValueError('Invalid or duplicate scene layers')
        layer_names = tuple(l.name for l in self.scene_layers)
        for layer in self.scene_layers:
            SceneLayer.from_dict(layer.to_dict())
        if self.object_visuals and len(self.object_visuals) != len(self.objects):
            raise ValueError('Visual transforms and decorations differ')
        for pose in self.object_visuals:
            pose.validate(tile_size=self.tile_size, layer_names=layer_names)
        positions=set()
        for x,y,kind in self.objects:
            if not (0 <= x < self.width and 0 <= y < self.height):
                raise ValueError('Decorative object outside arena')
            if kind not in ('crystal','column','crate') or (x,y) in positions:
                raise ValueError('Invalid or duplicate decoration')
            positions.add((x,y))
        valid_interactive_cells(self.interactive_cells, self.width, self.height,
            self.blocked, self.spawns, positions, self.bonus_cells)

    @classmethod
    def from_dict(cls, data: dict) -> 'ArenaSpec':
        obj=cls(width=int(data.get('width',14)),height=int(data.get('height',10)),
            tile_size=float(data.get('tile_size',1.9)), duration=float(data.get('duration',180)),
            player_speed=float(data.get('player_speed',6.2)),
            blocked=tuple(tuple(map(int,p)) for p in data.get('blocked',[])),
            spawns=tuple(tuple(map(int,p)) for p in data.get('spawns',[[1,4],[12,5]])),
            title=str(data.get('title','جزیره رنگ‌ها')), theme=str(data.get('theme','sky_island')),
            water_enabled=data.get('water_enabled',True),
            water_settings=WaterSettings.from_dict(data.get('water_settings')),
            scene_settings=SceneSettings.from_dict(data.get('scene_settings')),
            cinematic_settings=CinematicSettings.from_dict(data.get('cinematic_settings')),
            particles_enabled=data.get('particles_enabled',True),
            color_bomb_enabled=data.get('color_bomb_enabled',True),
            powers=PowerSettings.from_dict(data.get('powers')),
            match_rules=MatchRules.from_dict(data.get('match_rules')),
            grenade=GrenadeSettings.from_dict(data.get('grenade')),
            bonus_cells=tuple(tuple(p) for p in data.get('bonus_cells',[])),
            interactive_cells=tuple((p['x'],p['y'],p['kind'])
                for p in data.get('interactive_cells',[])),
            objects=tuple((int(o['x']),int(o['y']),str(o['kind'])) for o in data.get('objects',[])),
            scene_layers=parse_layers(data.get('scene_layers')),
            terrain=TerrainSettings.from_dict(data.get('terrain'),int(data.get('width',14)),int(data.get('height',10))),
            materials=MaterialLibrary.from_dict(data.get('materials')),
            particle_profiles=ParticleLibrary.from_dict(data.get('particle_profiles')),
            visual_logic=VisualGraph.from_dict(data.get('visual_logic')),
            ai_settings=AISettings.from_dict(data.get('ai_settings'),
                int(data.get('width',14)),int(data.get('height',10)),
                tuple(tuple(p) for p in data.get('blocked',[]))),
            physics=PhysicsSettings.from_dict(data.get('physics'),int(data.get('width',14)),
                        int(data.get('height',10)),
                        tuple(tuple(p) for p in data.get('blocked',[])),
                        tuple(tuple(p) for p in data.get('spawns',[[1,4],[12,5]]))),
            object_visuals=tuple(DecorTransform.from_object(o,
                tile_size=float(data.get('tile_size',1.9)),
                layer_names=tuple(l.name for l in parse_layers(data.get('scene_layers'))))
                for o in data.get('objects',[])))
        obj.validate()
        return obj

@dataclass
class Runner:
    number: int
    x: float
    y: float
    heading: float = 0.0
    moving: bool = False
    distance: float = 0.0

@dataclass(frozen=True)
class CaptureEvent:
    x: int
    y: int
    owner: int
    previous: int

class Match:
    def __init__(self,spec:ArenaSpec):
        spec.validate()
        self.spec=spec
        self.physics=PhysicsWorld(spec)
        self.graph_fired=set()  # host-authoritative once-only timed triggers
        self.elapsed=0.0
        self.paused=False
        self.finished=False
        self.winner: int | None = None
        self.blocked=set(spec.blocked)
        self.owner: list[list[int]]=[[0 for _ in range(spec.width)] for _ in range(spec.height)]
        self.runners: dict[int,Runner] = {
            i:Runner(i,*self.cell_center(*spec.spawns[i-1])) for i in (1,2)
        }
        self.score={1:0,2:0}
        self.bomb_cooldown={1:0.,2:0.}
        self.health={1:spec.grenade.max_health,2:spec.grenade.max_health}
        self.grenade_cooldown={1:0.,2:0.}
        self.grenades=[]  # id/owner/world landing + origin + remaining fuse
        self.grenade_events=[]  # transient spawn and detonate events
        self._grenade_serial=0
        self.power_cooldown={i:{key:0. for key in ABILITIES} for i in (1,2)}
        self.shield_left={1:0.,2:0.}
        self.speed_left={1:0.,2:0.}
        self.slow_left={1:0.,2:0.}
        self.frozen_left={1:0.,2:0.}
        self.emp_left={1:0.,2:0.}
        self.traps=[]  # {x,y,owner,ttl}; authoritative timer and trigger
        self.bonus_cells=set(spec.bonus_cells)
        self.interactive={(x,y):kind for x,y,kind in spec.interactive_cells}
        self.pad_cooldown={(x,y):0. for x,y,_ in spec.interactive_cells}
        self.interaction_events=[]  # pulse/boost effects for visuals and LAN
        self.last_ability=None
        # Host-authoritative airborne/ally power lifecycle; client displays snapshots.
        self.special_events=[]
        self.special_impacts=[]
        self._special_serial=0
        self.hazards=[]       # active zones: x, y, delay, ttl, hit
        self.hazard_events=[] # spawn/impact/clear; produced by authoritative simulation
        self.wave_number=0
        self._next_wave=spec.match_rules.survival_wave_period
        self.finish_reason=None
        self.capture_events: list[CaptureEvent]=[]
        for i in (1,2):
            self._claim(self.spec.spawns[i-1][0], self.spec.spawns[i-1][1], i)

    @property
    def remaining(self) -> float:
        return max(0.0, self.spec.duration-self.elapsed)

    @property
    def playable_tiles(self) -> int:
        return self.spec.width*self.spec.height-len(self.blocked)

    def cell_center(self,x:int,y:int)->tuple[float,float]:
        return ((x-(self.spec.width-1)/2)*self.spec.tile_size,
                (y-(self.spec.height-1)/2)*self.spec.tile_size)

    def world_cell(self,x:float,y:float)->tuple[int,int] | None:
        col=int((x/self.spec.tile_size)+(self.spec.width/2))
        row=int((y/self.spec.tile_size)+(self.spec.height/2))
        if 0<=col<self.spec.width and 0<=row<self.spec.height:
            return col,row
        return None

    def _claim(self,x:int,y:int,player:int)->None:
        if (x,y) in self.blocked: return
        # Shields preserve the territory directly around the protected runner.
        enemy=3-player
        if self.shield_left[enemy]>0:
            ax,ay=self.cell_center(x,y)
            runner=self.runners[enemy]
            if hypot(ax-runner.x,ay-runner.y)<self.spec.tile_size*1.55:return
        # Dome power protects a local territory bubble from hostile re-capture.
        for dome in self.special_events:
            if dome['kind']=='dome' and dome['owner']==enemy and dome['delay']>1e-8:
                if (x-dome['x'])**2+(y-dome['y'])**2<=4:return
        previous=self.owner[y][x]
        if previous==player:return
        weight=2 if self.spec.powers.double_score and (x,y) in self.bonus_cells else 1
        if previous:
            self.score[previous]-=weight
        self.owner[y][x]=player
        self.score[player]+=weight
        self.capture_events.append(CaptureEvent(x,y,player,previous))

    def _collides(self,x:float,y:float,radius:float=0.32)->bool:
        arena_half_x=self.spec.width*self.spec.tile_size/2
        arena_half_y=self.spec.height*self.spec.tile_size/2
        if not (-arena_half_x+radius<=x<=arena_half_x-radius and
                -arena_half_y+radius<=y<=arena_half_y-radius):
            return True
        for col,row in self.blocked:
            bx,by=self.cell_center(col,row)
            half=self.spec.tile_size/2
            near_x=max(bx-half,min(x,bx+half))
            near_y=max(by-half,min(y,by+half))
            if (x-near_x)**2+(y-near_y)**2 < radius**2:
                return True
        return False

    def _neutralize(self,x:int,y:int)->None:
        """Hazards remove territory without awarding a point to either team."""
        previous=self.owner[y][x]
        if not previous:return
        weight=2 if self.spec.powers.double_score and (x,y) in self.bonus_cells else 1
        self.score[previous]-=weight
        self.owner[y][x]=0
        self.capture_events.append(CaptureEvent(x,y,0,previous))

    def _survival_step(self,dt:float):
        """Seeded wave scheduling. Works with fixed ticks, no wall-clock randomness."""
        import random
        from math import hypot
        rules=self.spec.match_rules
        if rules.victory_mode!='survival':return
        for zone in self.hazards:
            if zone['delay']>0:
                zone['delay']=max(0.,zone['delay']-dt)
                if zone['delay']==0 and not zone['hit']:
                    zone['hit']=True
                    self._neutralize(zone['x'],zone['y'])
                    center=self.cell_center(zone['x'],zone['y'])
                    for i,runner in self.runners.items():
                        if hypot(runner.x-center[0],runner.y-center[1])<self.spec.tile_size*.82:
                            self.slow_left[i]=max(self.slow_left[i],1.6)
                    self.hazard_events.append({'type':'impact','x':zone['x'],'y':zone['y']})
            else:
                zone['ttl']=max(0.,zone['ttl']-dt)
        self.hazards=[z for z in self.hazards if z['ttl']>0]
        if self.elapsed+1e-8>=self._next_wave and self.elapsed<self.spec.duration:
            self.wave_number+=1
            self._next_wave+=rules.survival_wave_period
            all_cells=[(x,y) for y in range(self.spec.height) for x in range(self.spec.width)
                       if (x,y) not in self.blocked]
            rng=random.Random(rules.survival_seed+self.wave_number*7919)
            available=[c for c in all_cells if all((z['x'],z['y'])!=c for z in self.hazards)]
            count=min(len(available),rules.survival_intensity+min(5,self.wave_number//3))
            for x,y in rng.sample(available,count):
                self.hazards.append({'x':x,'y':y,'delay':.8,'ttl':2.4,'hit':False})
                self.hazard_events.append({'type':'warning','x':x,'y':y})

    def throw_grenade(self,player:int):
        """Place visible timed projectile. No immediate damage or capture."""
        if player not in (1,2):raise ValueError('Unknown player')
        cfg=self.spec.grenade
        if not cfg.enabled or self.finished or self.paused or self.grenade_cooldown[player]>0 or self.frozen_left[player]>0:
            return None
        if sum(item['owner']==player for item in self.grenades)>=2:return None
        cell=landing_cell(self,player)
        target_x,target_y=self.cell_center(*cell)
        origin=self.runners[player]
        self._grenade_serial+=1
        entry={'id':self._grenade_serial,'owner':player,'x':target_x,'y':target_y,
               'origin_x':origin.x,'origin_y':origin.y,'remaining':cfg.fuse,'fuse':cfg.fuse}
        self.grenades.append(entry)
        self.grenade_cooldown[player]=cfg.cooldown
        self.grenade_events.append({'type':'spawn',**entry})
        return dict(entry)

    def _grenades_step(self,dt):
        cfg=self.spec.grenade
        still=[]
        for bomb in self.grenades:
            bomb['remaining']=max(0.,bomb['remaining']-dt)
            if bomb['remaining']>1e-8:
                still.append(bomb)
                continue
            center_x,center_y=bomb['x'],bomb['y']
            radius=cfg.radius_tiles*self.spec.tile_size
            self.physics.blast(center_x,center_y,radius)
            affected=[]
            for row in range(self.spec.height):
                for col in range(self.spec.width):
                    if (col,row) in self.blocked:continue
                    wx,wy=self.cell_center(col,row)
                    if hypot(wx-center_x,wy-center_y)<=radius+1e-9:
                        self._claim(col,row,bomb['owner'])
                        affected.append((col,row))
            victims={}
            for player,runner in self.runners.items():
                if player==bomb['owner'] and not cfg.friendly_fire:continue
                harm=damage_at(hypot(runner.x-center_x,runner.y-center_y),radius,cfg.damage)
                if harm<=0:continue
                if self.shield_left[player]>0:harm=max(1,round(harm*.5))
                self.health[player]=max(0,self.health[player]-harm)
                victims[player]=harm
            self.grenade_events.append({'type':'explode','id':bomb['id'],
                   'owner':bomb['owner'],'x':center_x,'y':center_y,
                   'radius':radius,'damages':victims,'tiles':len(affected)})
        # Resolve simultaneous blasts in the same tick before deciding a result;
        # otherwise grenade ordering could unfairly cancel the second explosion.
        dead=[i for i in (1,2) if self.health[i]<=0]
        if dead:
            self.finished=True
            self.finish_reason='health'
            self.winner=(0 if len(dead)==2 else 3-dead[0])
        self.grenades=[] if self.finished else still

    def _finish_if_needed(self):
        if self.finished:return
        mode=self.spec.match_rules.victory_mode
        finish=False
        if mode=='territory':
            threshold=self.playable_tiles*self.spec.match_rules.territory_percent/100
            finish=any(sum(1 for row in self.owner for owner in row if owner==p)>=threshold
                       for p in (1,2))
        elif mode=='score':
            finish=any(value>=self.spec.match_rules.score_target for value in self.score.values())
        if finish or self.elapsed>=self.spec.duration-1e-9:
            self.finished=True
            self.finish_reason=(mode if finish or mode=='survival' else 'time')
            self.winner=1 if self.score[1]>self.score[2] else 2 if self.score[2]>self.score[1] else 0

    def tick(self,dt:float,commands:dict[int,tuple[float,float]] | None=None)->list[CaptureEvent]:
        """Advance game by dt seconds. Values capped in caller to fixed tick."""
        if dt<0 or dt>0.1:
            raise ValueError('Use a positive fixed time step <= 0.1 seconds')
        self.capture_events=[]
        self.interaction_events=[]
        self.hazard_events=[]
        self.grenade_events=[]
        self.special_impacts=[]
        if self.finished or self.paused:return []
        for pad in self.pad_cooldown:
            self.pad_cooldown[pad]=max(0.,self.pad_cooldown[pad]-dt)
        commands=commands or {}
        for player in (1,2):
            self.bomb_cooldown[player]=max(0.,self.bomb_cooldown[player]-dt)
            self.grenade_cooldown[player]=max(0.,self.grenade_cooldown[player]-dt)
            for key in ABILITIES:
                self.power_cooldown[player][key]=max(0.,self.power_cooldown[player][key]-dt-1e-9)
            for key in ('shield_left','speed_left','slow_left','frozen_left','emp_left'):
                timers=getattr(self,key)
                timers[player]=max(0.,timers[player]-dt)
        for trap in self.traps:
            trap['ttl']-=dt
        self.traps=[t for t in self.traps if t['ttl']>0]
        for i in (1,2):
            runner=self.runners[i]
            dx,dy=commands.get(i,(0.0,0.0))
            magnitude=hypot(dx,dy)
            if self.frozen_left[i]>0:
                runner.moving=False
                continue
            runner.moving=magnitude>1e-6
            if not runner.moving:continue
            dx,dy=dx/max(magnitude,1.0),dy/max(magnitude,1.0)
            speed=self.spec.player_speed
            if self.speed_left[i]>0:speed*=self.spec.powers.speed_multiplier
            if self.slow_left[i]>0:speed*=.50
            sx,sy=dx*dt*speed,dy*dt*speed
            if not self._collides(runner.x+sx,runner.y):runner.x+=sx
            if not self._collides(runner.x,runner.y+sy):runner.y+=sy
            runner.distance+=hypot(sx,sy)
            import math
            runner.heading=math.degrees(math.atan2(-dx,dy))
            cell=self.world_cell(runner.x,runner.y)
            if cell:
                self._claim(*cell,i)
                self._trigger_interactive(cell,i)
                for trap in list(self.traps):
                    if trap['owner']!=i and (trap['x'],trap['y'])==cell:
                        self.slow_left[i]=self.spec.powers.trap_slow_duration
                        self.traps.remove(trap)
        self.elapsed=min(self.spec.duration,self.elapsed+dt)
        self._survival_step(dt)
        self._grenades_step(dt)
        self._special_step(dt)
        self.physics.step(dt)
        # Start/time/capture/explosion nodes execute once in the authoritative
        # simulation and are never evaluated by rendering code.
        if dt>0:
            if not getattr(self,'_graph_started',False):
                self._graph_started=True
                self.spec.visual_logic.dispatch(self,'on_start')
            self.spec.visual_logic.dispatch(self,'on_time')
            pending=tuple(self.capture_events[:64])
            for capture in pending:
                if capture.owner in (1,2):
                    self.spec.visual_logic.dispatch(self,'on_capture',player=capture.owner,
                                                    cell=(capture.x,capture.y))
            for explosion in tuple(self.grenade_events):
                if explosion.get('type')=='explode':
                    cell=self.world_cell(explosion['x'],explosion['y'])
                    self.spec.visual_logic.dispatch(self,'on_grenade',player=explosion['owner'],cell=cell)
        self._finish_if_needed()
        return list(self.capture_events)

    def _trigger_interactive(self, cell, player):
        """Gameplay effect for a physical arena interaction, with shared cooldown."""
        kind=self.interactive.get(cell)
        if not kind or self.pad_cooldown[cell]>0:
            return
        self.pad_cooldown[cell]=INTERACTIVE_COOLDOWNS[kind]
        x,y=cell
        if kind=='speed_pad':
            self.speed_left[player]=max(self.speed_left[player],SPEED_PAD_DURATION)
        elif kind=='paint_fountain':
            for cx,cy in ((x,y),(x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                if 0<=cx<self.spec.width and 0<=cy<self.spec.height:
                    self._claim(cx,cy,player)
        self.interaction_events.append({'x':x,'y':y,'kind':kind,'player':player})

    def use_color_bomb(self,player:int) -> list[CaptureEvent] | None:
        """Capture a circular cluster around the player, with a 22-second cooldown.

        None means unavailable, [] means valid activation with no tiles changing.
        Reuses the same authoritative capture rules as walking and ignores walls.
        """
        if player not in (1,2):raise ValueError('Unknown player')
        if (self.finished or self.paused or not self.spec.color_bomb_enabled
            or self.bomb_cooldown[player]>0 or self.frozen_left[player]>0):
            return None
        self.bomb_cooldown[player]=22.0
        self.capture_events=[]
        center=self.world_cell(self.runners[player].x,self.runners[player].y)
        if center is None:return []
        cx,cy=center
        for row in range(max(0,cy-2),min(self.spec.height,cy+3)):
            for col in range(max(0,cx-2),min(self.spec.width,cx+3)):
                if (col-cx)**2+(row-cy)**2<=4:
                    self._claim(col,row,player)
        self._dispatch_outside_tick_captures()
        return list(self.capture_events)

    def _dispatch_outside_tick_captures(self):
        for capture in tuple(self.capture_events[:64]):
            if capture.owner in (1,2):
                self.spec.visual_logic.dispatch(self,'on_capture',player=capture.owner,
                                                cell=(capture.x,capture.y))
        self._finish_if_needed()

    def _special_spawn(self,kind,owner,x,y,delay,index=0,steps=1):
        self._special_serial+=1
        self.special_events.append({'id':self._special_serial,'kind':kind,
            'owner':owner,'x':x,'y':y,'delay':float(delay),
            'duration':float(delay),'index':index,'steps':steps})

    def _special_target(self,owner):
        """Choose a deterministic high-value, unblocked enemy cluster for homing."""
        enemy=3-owner
        candidates=[]
        for y in range(self.spec.height):
            for x in range(self.spec.width):
                if (x,y) in self.blocked:continue
                score=sum(3 if self.owner[ny][nx]==enemy else
                    1 if self.owner[ny][nx]==0 else 0
                    for ny in range(max(0,y-2),min(self.spec.height,y+3))
                    for nx in range(max(0,x-2),min(self.spec.width,x+3))
                    if (nx,ny) not in self.blocked and (nx-x)**2+(ny-y)**2<=4)
                if self.world_cell(self.runners[enemy].x,self.runners[enemy].y)==(x,y):score+=9
                candidates.append((score,-abs(x-self.spec.width//2)-abs(y-self.spec.height//2),-y,-x,x,y))
        return max(candidates)[-2:] if candidates else None

    def _special_step(self,dt):
        survivors=[]
        for entry in self.special_events:
            entry['delay']=max(0.,entry['delay']-dt)
            x,y,owner=entry['x'],entry['y'],entry['owner']
            kind=entry['kind']
            if kind=='dome':
                if entry['delay']>1e-8:survivors.append(entry)
                continue
            if entry['delay']>1e-8:
                survivors.append(entry)
                continue
            if kind=='allies':
                # Three allied paint-runners advance along valid cells, never
                # teleporting through blocked cells; no player hitbox is cloned.
                offsets=((1,0),(0,1),(-1,0))
                dx,dy=offsets[entry['index']]
                for nx,ny in ((x,y),(x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                    if (0<=nx<self.spec.width and 0<=ny<self.spec.height and
                        (nx,ny) not in self.blocked):self._claim(nx,ny,owner)
                self.special_impacts.append({'kind':kind,'owner':owner,'x':x,'y':y})
                entry['steps']-=1
                if entry['steps']>0:
                    nx,ny=x+dx,y+dy
                    if (0<=nx<self.spec.width and 0<=ny<self.spec.height and
                        (nx,ny) not in self.blocked):
                        entry['x'],entry['y']=nx,ny
                    entry['delay']=.48
                    entry['duration']=.48
                    survivors.append(entry)
            elif kind=='tornado':
                radius=1
                for row in range(max(0,y-radius),min(self.spec.height,y+radius+1)):
                    for col in range(max(0,x-radius),min(self.spec.width,x+radius+1)):
                        if (col,row) not in self.blocked and (col-x)**2+(row-y)**2<=radius**2+1:
                            self._claim(col,row,owner)
                opponent=3-owner;runner=self.runners[opponent]
                cx,cy=self.cell_center(x,y)
                if hypot(cx-runner.x,cy-runner.y)<=self.spec.tile_size*1.65:
                    self.slow_left[opponent]=max(self.slow_left[opponent],2.2)
                self.special_impacts.append({'kind':kind,'owner':owner,'x':x,'y':y})
                entry['steps']-=1
                if entry['steps']>0:
                    enemy_cell=self.world_cell(self.runners[opponent].x,self.runners[opponent].y) or (x,y)
                    choices=[]
                    for nx,ny in ((x+1,y),(x-1,y),(x,y+1),(x,y-1),(x,y)):
                        if 0<=nx<self.spec.width and 0<=ny<self.spec.height and (nx,ny) not in self.blocked:
                            dist=(nx-enemy_cell[0])**2+(ny-enemy_cell[1])**2
                            choices.append((dist,-abs(nx-enemy_cell[0])-abs(ny-enemy_cell[1]),nx,ny))
                    if choices:
                        _,_,nx,ny=min(choices)
                        entry['x'],entry['y']=nx,ny
                    entry['delay']=.32
                    entry['duration']=.32
                    survivors.append(entry)
            elif kind=='reclaim_wave':
                radius=max(1,5-entry['steps'])
                for row in range(max(0,y-radius),min(self.spec.height,y+radius+1)):
                    for col in range(max(0,x-radius),min(self.spec.width,x+radius+1)):
                        if (col,row) not in self.blocked and (col-x)**2+(row-y)**2<=radius**2:
                            self._claim(col,row,owner)
                self.special_impacts.append({'kind':kind,'owner':owner,'x':x,'y':y})
                entry['steps']-=1
                if entry['steps']>0:
                    entry['delay']=.18
                    entry['duration']=.18
                    survivors.append(entry)
            elif kind=='color_virus':
                for nx,ny in ((x,y),(x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                    if 0<=nx<self.spec.width and 0<=ny<self.spec.height and (nx,ny) not in self.blocked:
                        self._claim(nx,ny,owner)
                self.special_impacts.append({'kind':kind,'owner':owner,'x':x,'y':y})
                entry['steps']-=1
                if entry['steps']>0:
                    candidates=[]
                    for nx,ny in ((x+1,y),(x-1,y),(x,y+1),(x,y-1),(x,y)):
                        if 0<=nx<self.spec.width and 0<=ny<self.spec.height and (nx,ny) not in self.blocked:
                            score=sum(2 if self.owner[ry][rx]==3-owner else 1 if self.owner[ry][rx]==0 else 0
                                      for ry in range(max(0,ny-1),min(self.spec.height,ny+2))
                                      for rx in range(max(0,nx-1),min(self.spec.width,nx+2))
                                      if (rx,ry) not in self.blocked)
                            candidates.append((score,-abs(nx-x)-abs(ny-y),nx,ny))
                    if candidates:
                        _,_,entry['x'],entry['y']=max(candidates)
                    entry['delay']=.26
                    entry['duration']=.26
                    survivors.append(entry)
            elif kind=='freeze_opponent':
                for row in range(max(0,y-1),min(self.spec.height,y+2)):
                    for col in range(max(0,x-1),min(self.spec.width,x+2)):
                        if (col,row) not in self.blocked and (col-x)**2+(row-y)**2<=2:
                            self._claim(col,row,owner)
                opponent=3-owner;runner=self.runners[opponent]
                cx,cy=self.cell_center(x,y)
                if hypot(cx-runner.x,cy-runner.y)<=self.spec.tile_size*2.15:
                    self.frozen_left[opponent]=max(self.frozen_left[opponent],2.8)
                    self.slow_left[opponent]=max(self.slow_left[opponent],4.0)
                self.special_impacts.append({'kind':kind,'owner':owner,'x':x,'y':y})
            elif kind=='emp_storm':
                radius=1 if entry['steps']>2 else 2
                for row in range(max(0,y-radius),min(self.spec.height,y+radius+1)):
                    for col in range(max(0,x-radius),min(self.spec.width,x+radius+1)):
                        if (col,row) not in self.blocked and (col-x)**2+(row-y)**2<=radius**2+1:
                            self._claim(col,row,owner)
                opponent=3-owner
                self.emp_left[opponent]=max(self.emp_left[opponent],4.5)
                self.shield_left[opponent]=0.0
                self.speed_left[opponent]=0.0
                self.special_impacts.append({'kind':kind,'owner':owner,'x':x,'y':y})
                entry['steps']-=1
                if entry['steps']>0:
                    entry['delay']=.34
                    entry['duration']=.34
                    survivors.append(entry)
            elif kind=='teleport_portal':
                for row in range(max(0,y-1),min(self.spec.height,y+2)):
                    for col in range(max(0,x-1),min(self.spec.width,x+2)):
                        if (col,row) not in self.blocked and (col-x)**2+(row-y)**2<=2:
                            self._claim(col,row,owner)
                self.special_impacts.append({'kind':kind,'owner':owner,'x':x,'y':y})
            elif kind=='meteor_shower':
                radius=1 if entry['steps']>3 else 2
                cx,cy=self.cell_center(x,y)
                for row in range(max(0,y-radius),min(self.spec.height,y+radius+1)):
                    for col in range(max(0,x-radius),min(self.spec.width,x+radius+1)):
                        if (col,row) not in self.blocked and (col-x)**2+(row-y)**2<=radius**2+1:
                            self._claim(col,row,owner)
                opponent=3-owner; runner=self.runners[opponent]
                damage=min(70,self.spec.grenade.damage)
                dmg=damage_at(hypot(cx-runner.x,cy-runner.y), self.spec.tile_size*(radius+.3), damage)
                if dmg and self.shield_left[opponent]>0:dmg=max(1,round(dmg*.5))
                if dmg:self.health[opponent]=max(0,self.health[opponent]-dmg)
                self.physics.blast(cx,cy,self.spec.tile_size*(radius+.35))
                self.special_impacts.append({'kind':kind,'owner':owner,'x':x,'y':y})
                entry['steps']-=1
                if entry['steps']>0:
                    offsets=((2,0),(-2,0),(0,2),(0,-2),(1,1),(-1,-1))
                    dx,dy=offsets[(entry['steps']+entry['index'])%len(offsets)]
                    nx=max(0,min(self.spec.width-1,x+dx))
                    ny=max(0,min(self.spec.height-1,y+dy))
                    if (nx,ny) not in self.blocked: entry['x'],entry['y']=nx,ny
                    entry['delay']=.28; entry['duration']=.28; survivors.append(entry)
            elif kind=='paint_drones':
                for nx,ny in ((x,y),(x+1,y),(x,y+1)):
                    if 0<=nx<self.spec.width and 0<=ny<self.spec.height and (nx,ny) not in self.blocked:
                        self._claim(nx,ny,owner)
                self.special_impacts.append({'kind':kind,'owner':owner,'x':x,'y':y})
                entry['steps']-=1
                if entry['steps']>0:
                    opponent=3-owner
                    enemy=self.world_cell(self.runners[opponent].x,self.runners[opponent].y) or (x,y)
                    dirs=((1,0),(0,1),(-1,0),(0,-1),(0,0))
                    choices=[]
                    for dx,dy in dirs:
                        nx,ny=x+dx,y+dy
                        if 0<=nx<self.spec.width and 0<=ny<self.spec.height and (nx,ny) not in self.blocked:
                            dist=(nx-enemy[0])**2+(ny-enemy[1])**2
                            choices.append((dist,dx!=0 and dy!=0,nx,ny))
                    if choices:
                        _,_,entry['x'],entry['y']=min(choices)
                    entry['delay']=.33;entry['duration']=.33;survivors.append(entry)
            elif kind=='hologram_decoys':
                for nx,ny in ((x,y),(x-1,y),(x,y-1)):
                    if 0<=nx<self.spec.width and 0<=ny<self.spec.height and (nx,ny) not in self.blocked:
                        self._claim(nx,ny,owner)
                opponent=3-owner;runner=self.runners[opponent]
                cx,cy=self.cell_center(x,y)
                if hypot(cx-runner.x,cy-runner.y)<=self.spec.tile_size*1.4:
                    self.slow_left[opponent]=max(self.slow_left[opponent],1.4)
                self.special_impacts.append({'kind':kind,'owner':owner,'x':x,'y':y})
                entry['steps']-=1
                if entry['steps']>0:
                    offsets=((1,0),(0,1),(-1,0),(0,-1))
                    dx,dy=offsets[(entry['steps']+entry['index'])%4]
                    nx,ny=x+dx,y+dy
                    if 0<=nx<self.spec.width and 0<=ny<self.spec.height and (nx,ny) not in self.blocked:
                        entry['x'],entry['y']=nx,ny
                    entry['delay']=.30;entry['duration']=.30;survivors.append(entry)
            elif kind=='giant_robot':
                radius=2
                cx,cy=self.cell_center(x,y)
                for row in range(max(0,y-radius),min(self.spec.height,y+radius+1)):
                    for col in range(max(0,x-radius),min(self.spec.width,x+radius+1)):
                        if (col,row) not in self.blocked and (col-x)**2+(row-y)**2<=radius**2+1:
                            self._claim(col,row,owner)
                opponent=3-owner; runner=self.runners[opponent]
                dmg=damage_at(hypot(cx-runner.x,cy-runner.y), self.spec.tile_size*2.3, min(90,self.spec.grenade.damage+12))
                if dmg and self.shield_left[opponent]>0:dmg=max(1,round(dmg*.5))
                if dmg:self.health[opponent]=max(0,self.health[opponent]-dmg)
                self.physics.blast(cx,cy,self.spec.tile_size*2.1)
                self.special_impacts.append({'kind':kind,'owner':owner,'x':x,'y':y})
                entry['steps']-=1
                if entry['steps']>0:
                    enemy=self.world_cell(self.runners[opponent].x,self.runners[opponent].y) or (x,y)
                    choices=[]
                    for nx,ny in ((x+1,y),(x-1,y),(x,y+1),(x,y-1),(x,y)):
                        if 0<=nx<self.spec.width and 0<=ny<self.spec.height and (nx,ny) not in self.blocked:
                            dist=(nx-enemy[0])**2+(ny-enemy[1])**2
                            choices.append((dist,nx,ny))
                    if choices:
                        _,entry['x'],entry['y']=min(choices)
                    entry['delay']=.40;entry['duration']=.40;survivors.append(entry)
            else:
                radius=2 if kind in ('missile','airstrike','orbital_laser') else 1
                cx,cy=self.cell_center(x,y)
                for row in range(max(0,y-radius),min(self.spec.height,y+radius+1)):
                    for col in range(max(0,x-radius),min(self.spec.width,x+radius+1)):
                        if (col,row) not in self.blocked and (col-x)**2+(row-y)**2<=radius**2:
                            self._claim(col,row,owner)
                self.physics.blast(cx,cy,self.spec.tile_size*(radius+0.4))
                if kind in ('missile','orbital_laser'):
                    opponent=3-owner; runner=self.runners[opponent]
                    damage=min(65,self.spec.grenade.damage) if kind=='missile' else min(85,self.spec.grenade.damage+10)
                    dmg=damage_at(hypot(cx-runner.x,cy-runner.y),
                                  self.spec.tile_size*(radius+.4),damage)
                    if dmg and self.shield_left[opponent]>0:dmg=max(1,round(dmg*.5))
                    if dmg:self.health[opponent]=max(0,self.health[opponent]-dmg)
                self.special_impacts.append({'kind':kind,'owner':owner,'x':x,'y':y})
        self.special_events=survivors
        dead=[i for i in (1,2) if self.health[i]<=0]
        if dead:
            self.finished=True;self.finish_reason='health'
            self.winner=0 if len(dead)==2 else 3-dead[0]

    def use_ability(self,player:int,ability:str) -> list[CaptureEvent] | None:
        """Authoritative activation; None means rejected/charging, [] non-capture action."""
        if player not in (1,2):raise ValueError('Unknown player')
        if ability not in ABILITIES:raise ValueError('Unknown ability')
        if self.finished or self.paused or self.frozen_left[player]>0 or (ability not in ('airstrike','missile','allies') and not getattr(self.spec.powers,ability)):return None
        if self.emp_left[player]>0:return None
        if self.power_cooldown[player][ability]>0:return None
        runner=self.runners[player]
        current=self.world_cell(runner.x,runner.y)
        if current is None:return None
        self.capture_events=[]
        settings=self.spec.powers
        if ability=='spray':
            theta=radians(runner.heading)
            dx,dy=-sin(theta),cos(theta)
            if abs(dx)>=abs(dy): step=(1 if dx>0 else -1,0)
            else:step=(0,1 if dy>0 else -1)
            for distance in range(1,settings.spray_range+1):
                x=current[0]+distance*step[0];y=current[1]+distance*step[1]
                if not (0<=x<self.spec.width and 0<=y<self.spec.height) or (x,y) in self.blocked:break
                self._claim(x,y,player)
        elif ability=='shield':
            self.shield_left[player]=settings.shield_duration
        elif ability=='speed':
            self.speed_left[player]=settings.speed_duration
        elif ability=='trap':
            if any(t['owner']==player and (t['x'],t['y'])==current for t in self.traps):return None
            mine=[t for t in self.traps if t['owner']==player]
            if len(mine)>=3:self.traps.remove(mine[0])
            self.traps.append({'x':current[0],'y':current[1], 'owner':player,'ttl':settings.trap_duration})
        elif ability in ('airstrike','missile','allies','tornado','orbital_laser','dome','reclaim_wave','color_virus','freeze_opponent','emp_storm','teleport_portal','meteor_shower','paint_drones','hologram_decoys','giant_robot'):
            required=3 if ability in ('airstrike','allies','paint_drones') else 2 if ability in ('teleport_portal','hologram_decoys') else 1
            if len(self.special_events)+required>18:return None
            if ability=='airstrike':
                # Three low-flying jets independently bombard enemy-heavy lanes.
                choices=[(sum(self.owner[y][x]!=player and (x,y) not in self.blocked
                              for x in range(self.spec.width)),y)
                         for y in range(self.spec.height)]
                rows=[item[1] for item in sorted(choices,reverse=True)[:3]]
                for index,row in enumerate(rows):
                    cells=[x for x in range(self.spec.width) if (x,row) not in self.blocked]
                    if cells:self._special_spawn('airstrike',player,cells[(len(cells)* (index+1))//4],row,1.25+index*.43,index)
            elif ability=='missile':
                target=self._special_target(player)
                if target:self._special_spawn('missile',player,*target,1.65)
            elif ability=='allies':
                # Three friendly clones materialize close to the summoner.
                for index,(dx,dy) in enumerate(((0,0),(1,0),(0,1))):
                    x,y=current[0]+dx,current[1]+dy
                    if 0<=x<self.spec.width and 0<=y<self.spec.height and (x,y) not in self.blocked:
                        self._special_spawn('allies',player,x,y,.35+index*.20,index,8)
            elif ability=='tornado':
                self._special_spawn('tornado',player,current[0],current[1],.15,0,7)
            elif ability=='orbital_laser':
                target=self._special_target(player)
                if target:self._special_spawn('orbital_laser',player,*target,1.75)
            elif ability=='dome':
                if any(item['kind']=='dome' and item['owner']==player and item['delay']>1e-8 and (item['x'],item['y'])==current for item in self.special_events):
                    return None
                for row in range(max(0,current[1]-1),min(self.spec.height,current[1]+2)):
                    for col in range(max(0,current[0]-1),min(self.spec.width,current[0]+2)):
                        if (col,row) not in self.blocked and (col-current[0])**2+(row-current[1])**2<=2:
                            self._claim(col,row,player)
                self._special_spawn('dome',player,current[0],current[1],6.0)
            elif ability=='reclaim_wave':
                self._special_spawn('reclaim_wave',player,current[0],current[1],.12,0,4)
            elif ability=='color_virus':
                target=self._special_target(player)
                if not target:return None
                self._special_spawn('color_virus',player,*target,.55,0,5)
            elif ability=='freeze_opponent':
                target=self.world_cell(self.runners[3-player].x,self.runners[3-player].y) or self._special_target(player)
                if not target:return None
                self._special_spawn('freeze_opponent',player,*target,.68)
            elif ability=='emp_storm':
                target=self._special_target(player)
                if not target:return None
                self._special_spawn('emp_storm',player,*target,.90,0,4)
            elif ability=='teleport_portal':
                target=self._special_target(player)
                if target and target!=current:
                    sx,sy=self.cell_center(*target)
                    self.runners[player].x,self.runners[player].y=sx,sy
                    for row in range(max(0,target[1]-1),min(self.spec.height,target[1]+2)):
                        for col in range(max(0,target[0]-1),min(self.spec.width,target[0]+2)):
                            if (col,row) not in self.blocked and (col-target[0])**2+(row-target[1])**2<=2:
                                self._claim(col,row,player)
                    self._special_spawn('teleport_portal',player,current[0],current[1],.18,0,1)
                    self._special_spawn('teleport_portal',player,target[0],target[1],.82,1,1)
                else:return None
            elif ability=='meteor_shower':
                target=self._special_target(player)
                if not target:return None
                self._special_spawn('meteor_shower',player,*target,.52,0,6)
            elif ability=='paint_drones':
                for index,(dx,dy) in enumerate(((0,0),(1,0),(0,1))):
                    x,y=current[0]+dx,current[1]+dy
                    if 0<=x<self.spec.width and 0<=y<self.spec.height and (x,y) not in self.blocked:
                        self._special_spawn('paint_drones',player,x,y,.28+index*.16,index,6)
            elif ability=='hologram_decoys':
                for index,(dx,dy) in enumerate(((0,0),(0,1))):
                    x,y=current[0]+dx,current[1]+dy
                    if 0<=x<self.spec.width and 0<=y<self.spec.height and (x,y) not in self.blocked:
                        self._special_spawn('hologram_decoys',player,x,y,.20+index*.16,index,5)
            else:  # giant_robot
                target=self._special_target(player) or current
                self._special_spawn('giant_robot',player,target[0],target[1],.42,0,5)
        elif ability=='chain':
            queue=deque([(current[0],current[1],0)])
            visited={current}
            while queue and len(visited)<45 and len(self.capture_events)<16:
                x,y,depth=queue.popleft()
                if depth>=settings.chain_radius:continue
                for nx,ny in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                    if (nx,ny) in visited:continue
                    visited.add((nx,ny))
                    if not (0<=nx<self.spec.width and 0<=ny<self.spec.height) or (nx,ny) in self.blocked:continue
                    self._claim(nx,ny,player)
                    queue.append((nx,ny,depth+1))
        self.power_cooldown[player][ability]=COOLDOWNS[ability]
        self.last_ability={'player':player,'ability':ability,'x':runner.x,'y':runner.y}
        self._dispatch_outside_tick_captures()
        return list(self.capture_events)

    def snapshot(self)->dict:
        return {'elapsed':round(self.elapsed,4),'remaining':round(self.remaining,4),
                'finish_reason':self.finish_reason,'wave_number':self.wave_number,
                'hazards':[dict(z) for z in self.hazards],
                'finished':self.finished,'winner':self.winner,
                'owners':[list(line) for line in self.owner],
                'scores':dict(self.score),
                'bomb_cooldown':dict(self.bomb_cooldown),
                'health':dict(self.health),
                'grenade_cooldown':dict(self.grenade_cooldown),
                'grenades':[dict(item) for item in self.grenades],
                'special_events':[dict(item) for item in self.special_events],
                'physics':self.physics.snapshot(),
                'graph_fired':sorted(self.graph_fired),
                'power_cooldown':{i:dict(c) for i,c in self.power_cooldown.items()},
                'shield_left':dict(self.shield_left),'speed_left':dict(self.speed_left),
                'slow_left':dict(self.slow_left),'frozen_left':dict(self.frozen_left),
                'emp_left':dict(self.emp_left),
                'traps':[dict(t) for t in self.traps],
                'pad_cooldown':{f'{x},{y}':round(value,4) for (x,y),value in self.pad_cooldown.items()},
                'players':{number: {'x':runner.x,'y':runner.y,'heading':runner.heading}
                           for number,runner in self.runners.items()}}
