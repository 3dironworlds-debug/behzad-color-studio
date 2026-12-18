"""Sky-island arena: beveled claimable floor, floating island, neon rails,
crystal towers, and obstacle crates. Built entirely as real 3D geometry.
"""
from __future__ import annotations
import math
from panda3d.core import AmbientLight, DirectionalLight, PointLight, Vec3, Material, TransparencyAttrib, Fog, LODNode
from game.territory.geometry import box, tile, uv_sphere, torus, cylinder
from game.territory.instances import attach_mesh_instance
from game.territory.themes import get_theme
from game.territory.environment import Environment
from game.territory.lighting_quality import shadow_budget
from game.territory.material_profiles import configure_material
from game.territory.material_runtime import apply_material
from game.core.optimization import OptimizationSettings

NEUTRAL=(.29,.36,.54,1)
BLUE=(.015,.70,1.0,1)
ORANGE=(1,.41,.045,1)

class ArenaVisual:
    def __init__(self,base,session):
        self.base=base;self.session=session;self.spec=session.spec
        self.root=base.render.attachNewNode('floating_color_island')
        self.theme=get_theme(self.spec.theme)
        self._boxes={}
        self._spheres=uv_sphere()
        self._rings={}
        self._tiles={}
        self._color={}
        self._flash={}
        self._trap_markers={}
        self._underlays={}
        self._interactive_nodes={}
        self._interactive_flash={}
        self._hazard_markers={}
        self._time=0
        self._material_textures={}
        self._lights()
        self._architecture()
        from game.territory.terrain_mesh import create_terrain_mesh
        self.terrain_mesh=create_terrain_mesh(self.root,self.spec,
            self.base.game_settings.get('graphics_quality','balanced'),
            self.base.loader,self._material_textures)
        self.environment=Environment(self)
        self._build_tiles()
        self._obstacles()
        self._editor_objects()
        self._physics_objects()
        self._interactive_decorations()
        self._decoration()

    def node(self,parent,geom,pos,scale,color):
        n=attach_mesh_instance(parent,geom)
        n.setPos(*pos)
        n.setScale(*scale)
        n.setColor(*color)
        n.setTwoSided(True)
        return n

    def add_box(self,parent,x,y,z,size=(1,1,1),color=(1,1,1,1)):
        return self.node(parent,self._get_box(),(x,y,z),size,color)

    def _get_box(self):
        if 'unit' not in self._boxes:self._boxes['unit']=box('unit_box')
        return self._boxes['unit']

    def add_sphere(self,parent,x,y,z,scale=(1,1,1),color=(1,1,1,1)):
        n=self.node(parent,self._spheres,(x,y,z),scale,color)
        if color[3]<1:n.setTransparency(TransparencyAttrib.MAlpha)
        return n

    def add_ring(self,parent,x,y,z,major=1,minor=.06,color=(1,1,1,1)):
        k=(major,minor)
        if k not in self._rings:self._rings[k]=torus(f'ring_{len(self._rings)}',major,minor)
        return self.node(parent,self._rings[k],(x,y,z),(1,1,1),color)

    def _material_override(self, node, slot):
        style=self.spec.materials.get(slot)
        if style is not None:
            apply_material(node,style,self.base.game_settings.get('graphics_quality','balanced'),
                           self.base.loader,self._material_textures)

    def _lights(self):
        amb=AmbientLight('ambient_sky')
        settings=self.spec.scene_settings
        amb.setColor(tuple(min(1.65,v*settings.ambient_intensity) for v in self.theme.ambient[:3])+(1,))
        self.root.setLight(self.root.attachNewNode(amb))
        sun=DirectionalLight('warm_sun')
        warm=settings.light_warmth
        sun.setColor(tuple(min(1.8,max(0.,self.theme.sun[i]*settings.sun_intensity*(1.+warm*factor)))
                           for i,factor in enumerate((.15,0.,-.28)))+(1,))
        sn=self.root.attachNewNode(sun)
        if hasattr(sn,'setPos'):sn.setPos(-16,-24,32)
        sn.setHpr(-37,-62,0)
        self.sun_node=sn
        self.shadow_active=False
        # 0.12: one tighter shadow-map frustum only in HIGH tier. Avoid more
        # shadow-casting lights, which would multiply expensive render passes.
        tier=getattr(getattr(self,'base',None),'game_settings',{}).get('graphics_quality','balanced')
        from game.territory.lighting_quality import shadow_budget
        budget=shadow_budget(tier,getattr(self.spec,'width',14),getattr(self.spec,'height',10),getattr(self.spec,'tile_size',1.9))
        self.shadow_map_size=budget.map_size
        if budget.enabled:
            try:
                sun.getLens().setFilmSize(budget.film_width,budget.film_height)
                sun.getLens().setNearFar(budget.near,budget.far)
                sun.setShadowCaster(True,budget.map_size,budget.map_size)
                # Panda3D's shadow-map receiver requires its automatic shader
                # generator. Explicit ocean GLSL on its child overrides this.
                if getattr(self.base,'pbr_pipeline',None) is None:
                    self.root.setShaderAuto()
                self.shadow_active=True
            except Exception as exc:
                try:sun.setShadowCaster(False)
                except (AttributeError,TypeError,RuntimeError):pass
                try:self.root.clearShader()
                except (AttributeError,TypeError,RuntimeError):pass
                print('[BCT] Shadows disabled on this driver:',exc)
        self.root.setLight(sn)
        fill=DirectionalLight('cool_fill')
        fill.setColor(tuple(min(1.8,v*settings.fill_intensity) for v in self.theme.fill[:3])+(1,))
        fn=self.root.attachNewNode(fill)
        fn.setHpr(132,-32,0)
        self.root.setLight(fn)
        self.scene_fog=None
        if settings.fog_density>0:
            fog=Fog('distance_haze')
            # Panda3D Fog.setColor accepts THREE RGB scalars (or one LColor).
            # Four RGBA positional scalars crash before the arena is rendered:
            # TypeError: set_color() takes 2 or 4 arguments (5 given).
            fog.setColor(*self.theme.sky[2])
            fog.setMode(Fog.MExponential)
            fog.setExpDensity(settings.fog_density)
            self.root.setFog(fog)
            self.scene_fog=fog
        self.scene_lights=(amb,sun,fill)

    def _architecture(self):
        W=self.spec.width*self.spec.tile_size
        H=self.spec.height*self.spec.tile_size
        self.W=W;self.H=H
        # Layered cliff-like floating island, reflective deck, dark magnetic skirt.
        self.add_box(self.root,0,0,-.63,(W+2.1,H+2.1,1.25),self.theme.stone)
        self.add_box(self.root,0,0,-1.36,(W+1.15,H+1.15,.28),(.04,.09,.17,1))
        self.add_box(self.root,0,0,-.05,(W+1.50,H+1.50,.17),self.theme.floor)
        # Continuous rails beyond floor, double-color translucent accents.
        for s in (-1,1):
            self.add_box(self.root,0,s*(H/2+.68),.28,(W+1.6,.23,.43),self.theme.stone)
            self.add_box(self.root,s*(W/2+.67),0,.28,(.23,H+1.65,.43),self.theme.stone)
            self.add_box(self.root,0,s*(H/2+.68),.53,(W+1.6,.12,.10),self.theme.trim if s==-1 else (1,.55,.12,1))
            self.add_box(self.root,s*(W/2+.67),0,.53,(.11,H+1.65,.10),self.theme.trim if s==-1 else (1,.55,.12,1))
        # Twin luminous energy conduits around the deck, with a dark inset band.
        self.add_box(self.root,0,0,-1.72,(W+1.15,H+1.15,.22),(.035,.06,.13,1))
        for y_sign in (-1,1):
            a=self.add_box(self.root,0,y_sign*(H/2+.64),-.18,
                           (W+1.35,.10,.11),self.theme.trim)
            a.setLightOff()
        # Floating base lower tiers and corner engine pods.
        for x in (-W/2+1.1,W/2-1.1):
            for y in (-H/2+1.1,H/2-1.1):
                self.add_box(self.root,x,y,-1.8,(2.2,2.2,.95),(.06,.11,.20,1))
                self.add_sphere(self.root,x,y,-2.4,scale=(.65,.65,.18),color=(.13,.69,1,1))
        for y in (-H/2-1,H/2+1):
            for x in range(-int(W/2)+2,int(W/2)-1,3):
                col=(.1,.52,.91,1) if y<0 else (1,.38,.12,1)
                self.add_box(self.root,x,y,-.49,(.95,.12,.10),col)

    def _build_tiles(self):
        tile_mesh=tile(size=self.spec.tile_size-.11)
        self.tile_material=Material()
        configure_material(self.tile_material,'deck',self.base.game_settings.get('graphics_quality','balanced'))
        # Map-authored shine remains meaningful for balanced-tier legacy renders.
        if self.base.game_settings.get('graphics_quality','balanced')=='balanced':
            self.tile_material.setShininess(self.spec.scene_settings.metal_shine)
        for row in range(self.spec.height):
            for col in range(self.spec.width):
                if (col,row) in self.session.blocked:continue
                x,y=self.session.cell_center(col,row)
                # A bright, independently addressable light trim below every bevel.
                # Only the trim and the actual tile change color when territory flips.
                underlay=self.add_box(self.root,x,y,.283,
                        (self.spec.tile_size-.01,self.spec.tile_size-.01,.064),
                        (.09,.20,.31,1))
                underlay.setLightOff()
                self._underlays[(col,row)]=underlay
                n=self.node(self.root,tile_mesh,(x,y,.38),(1,1,1),self.theme.floor)
                n.setMaterial(self.tile_material)
                self._material_override(n,'deck')
                # Individual inlay marks catch the stage light.
                self._tiles[(col,row)]=n
                owner=self.session.owner[row][col]
                self._color[(col,row)]=[*(BLUE if owner==1 else ORANGE if owner==2 else self.theme.floor)]
                n.setColor(*self._color[(col,row)])
                if (col,row) in self.session.bonus_cells and self.spec.powers.double_score:
                    highlight=self.add_ring(self.root,x,y,.71,major=.50,minor=.055,color=(1.,.79,.13,1.))
                    highlight.setLightOff()
                if (col+row)%7==0:
                    self.add_box(self.root,x,y,.64,(.30,.045,.020),(.82,.94,1,1))

    def _obstacles(self):
        for col,row in self.session.blocked:
            x,y=self.session.cell_center(col,row)
            self.add_box(self.root,x,y,.10,(self.spec.tile_size-.1,self.spec.tile_size-.1,.35),(.11,.16,.31,1))
            self.add_box(self.root,x,y,.98,(1.42,1.42,1.45),(.22,.27,.42,1))
            self.add_box(self.root,x,y,1.74,(1.52,1.52,.11),(.40,.51,.69,1))
            # Layered armor and faceted highlights, all static/low-cost meshes.
            for side in (-1,1):
                self.add_box(self.root,x+side*.55,y,.93,(.105,1.20,.30),(.37,.49,.67,1))
            self.add_box(self.root,x,y,1.72,(.90,.90,.055),(.70,.83,.96,1))
            self.add_box(self.root,x,y,1.58,(1.56,.10,.10),(.07,.8,1,1) if col<self.spec.width/2 else (1,.48,.11,1))
            self.add_box(self.root,x,y,.98,(.12,1.48,.10),(.65,.82,1,1))
            self.add_box(self.root,x,y,.98,(1.48,.12,.10),(.65,.82,1,1))

    def _editor_objects(self):
        """Authored map decorations get optional camera-distance geometry LOD.

        LOD only replaces the *visible decoration mesh*. Physics, capture tiles,
        interactive pads, collision blockers and player GLBs remain unchanged.
        Disabled LOD uses the original hierarchy to preserve legacy visuals.
        """
        from game.core.decor import DecorTransform
        options=OptimizationSettings.from_dict(self.base.game_settings.get('optimization',{}))
        self.editor_object_nodes={}
        self.lod_objects=[]
        for index,(col,row,kind) in enumerate(self.spec.objects):
            x,y=self.session.cell_center(col,row)
            pose=(self.spec.object_visuals[index] if self.spec.object_visuals
                  else DecorTransform())
            parent=self.root.attachNewNode('decor_%s_%s_%s'%(kind,col,row))
            parent.setPos(x+pose.offset[0],y+pose.offset[1],pose.offset[2])
            parent.setH(pose.yaw)
            parent.setScale(pose.scale)
            self.editor_object_nodes[(col,row)]=parent
            detail=parent
            if options.lod_enabled:
                lod=LODNode('decor_lod_'+kind)
                # Panda LOD switches are [near: 0..threshold] then
                # [proxy: threshold..very_far]; only one child is rendered.
                lod.addSwitch(options.lod_near_distance,0.)
                lod.addSwitch(100000.,options.lod_near_distance)
                lod_path=parent.attachNewNode(lod)
                detail=lod_path.attachNewNode('high_detail')
                proxy=lod_path.attachNewNode('low_detail')
                if kind=='crystal':
                    self.add_box(proxy,0,0,1.,(.65,.65,1.35),(.75,.43,.95,1))
                elif kind=='column':
                    self.add_box(proxy,0,0,.95,(.7,.7,1.70),(.44,.64,.76,1))
                elif kind=='crate':
                    self.add_box(proxy,0,0,.88,(.9,.9,.95),(.55,.38,.28,1))
                self.lod_objects.append(lod_path)
            if kind == 'crystal':
                self.add_box(detail,0,0,.75,(.55,.55,.48),(.30,.23,.61,1))
                self.add_sphere(detail,0,0,1.32,scale=(.46,.46,.68),color=(.85,.38,1,1))
                self.add_ring(detail,0,0,1.47,major=.55,minor=.055,color=(.23,.86,1,1))
            elif kind == 'column':
                self.add_box(detail,0,0,.80,(.65,.65,1.4),(.40,.56,.72,1))
                self.add_box(detail,0,0,1.65,(.9,.9,.18),(.12,.84,.87,1))
            elif kind == 'crate':
                self.add_box(detail,0,0,.84,(.85,.85,.85),(.43,.30,.23,1))
                self.add_box(detail,0,0,1.32,(.95,.95,.12),(.85,.58,.21,1))
            self._material_override(parent,kind)

    def _physics_objects(self):
        """Independent runtime geometry for authoritative falling / breakable props."""
        self.physics_nodes=[]
        self.physics_fragments={}
        for index,body in enumerate(self.session.physics.bodies):
            cfg=self.spec.physics.bodies[index]
            pivot=self.root.attachNewNode('physics_'+str(index))
            if cfg.kind=='sphere':
                self.add_sphere(pivot,0,0,0,scale=(.37,.37,.37),color=(.25,.86,1.,1.))
                self.add_ring(pivot,0,0,0,major=.43,minor=.035,color=(.93,.93,1.,1.))
            else:
                self.add_box(pivot,0,0,0,(.74,.74,.74),(.84,.48,.19,1.))
                self.add_box(pivot,0,0,.21,(.75,.75,.08),(1.,.78,.33,1.))
            self.physics_nodes.append(pivot)
        self._update_physics_objects(0.)

    def _update_physics_objects(self,dt):
        for i,(pivot,body) in enumerate(zip(self.physics_nodes,self.session.physics.bodies)):
            if body.broken:
                if not pivot.isHidden():
                    pivot.hide()
                    # Bounded fragments are purely visual: no fragments in LAN state.
                    fragments=self.root.attachNewNode('physics_shards_'+str(i))
                    for n in range(4):
                        piece=self.add_box(fragments,body.x+(n%2-.5)*.31,
                            body.y+(n//2-.5)*.31,max(.75,body.z)+.08,
                            (.22,.22,.22),(.92,.46,.12,1.))
                        piece.setH(25+n*45)
                    self.physics_fragments[i]=[fragments,1.0]
            else:
                pivot.show()
                pivot.setPos(body.x,body.y,body.z)
                pivot.setH((body.x+body.y)*11.)
        for i,(root,remaining) in list(self.physics_fragments.items()):
            remaining-=dt
            if remaining<=0:
                root.removeNode();del self.physics_fragments[i]
            else:
                root.setZ(root.getZ()+dt*.15)
                root.setColorScale(1,1,1,max(.0,min(1.,remaining)))
                self.physics_fragments[i][1]=remaining

    def _interactive_decorations(self):
        """Animated glossy tiles, luminous discs and floating cores for arena devices."""
        for col,row,kind in self.spec.interactive_cells:
            x,y=self.session.cell_center(col,row)
            parent=self.root.attachNewNode('game_interactive_'+kind)
            parent.setPos(x,y,.83)
            color=(.12,.92,.60,1.) if kind=='speed_pad' else (1.,.44,.76,1.)
            halo=self.add_ring(parent,0,0,.03,major=.62,minor=.045,color=color)
            halo.setLightOff()
            self.add_box(parent,0,0,-.12,(.85,.85,.10),(.08,.19,.27,1.))
            center=self.add_sphere(parent,0,0,.19,scale=(.20,.20,.18),color=color)
            center.setLightOff()
            if kind=='paint_fountain':
                self.add_ring(parent,0,0,.30,major=.28,minor=.038,color=(.95,.89,1.,1.))
            self._interactive_nodes[(col,row)]=(parent,halo,center,color)

    def trigger_interaction(self,x,y,player):
        if (x,y) in self._interactive_nodes:
            self._interactive_flash[(x,y)]=.6

    def _update_survival_hazards(self):
        """Capped 3D warning rings before the timed paint storm impacts."""
        active={(z['x'],z['y']):z for z in self.session.hazards}
        for key in list(self._hazard_markers):
            if key not in active:
                marker,orb=self._hazard_markers.pop(key)
                marker.removeNode();orb.removeNode()
        for (col,row),zone in active.items():
            x,y=self.session.cell_center(col,row)
            if (col,row) not in self._hazard_markers:
                ring=self.add_ring(self.root,x,y,.83,major=.68,minor=.065,color=(1.,.72,.12,1.))
                orb=self.add_sphere(self.root,x,y,1.0,scale=(.14,.14,.10),color=(1.,.70,.12,1.))
                ring.setLightOff();orb.setLightOff()
                self._hazard_markers[(col,row)]=(ring,orb)
            ring,orb=self._hazard_markers[(col,row)]
            if zone['delay']>0:
                tint=(1.,.75,.16,1.)
                pulsate=1.+.18*math.sin(self._time*15.)
            else:
                tint=(1.,.22,.35,1.)
                pulsate=1.+.08*math.sin(self._time*8.)
            ring.setColor(*tint)
            orb.setColor(*tint)
            ring.setScale(pulsate)
            ring.setH(self._time*125)
            orb.setZ(.96+.12*math.sin(self._time*9))

    def _crystal(self,x,y,color):
        self.add_box(self.root,x,y,-.05,(2,2,.58),(.10,.15,.29,1))
        self.add_box(self.root,x,y,.40,(1.64,1.64,.18),(.38,.47,.70,1))
        self.add_box(self.root,x,y,1.10,(.34,.34,1.42),(.72,.82,.99,1))
        self.add_sphere(self.root,x,y,1.96,scale=(.48,.48,.64),color=color)
        ring=self.add_ring(self.root,x,y,1.95,major=.72,minor=.07,color=color)
        ring.setP(22)
        return ring

    def _decoration(self):
        W,H=self.W,self.H
        self.spinning=[]
        for x in (-W/2-2.0,W/2+2.0):
            for y in (-H/2-1.7,H/2+1.7):
                col=(.11,.79,1,1) if x<0 else (1,.55,.16,1)
                self.spinning.append(self._crystal(x,y,col))
        # Two visible team pylons, not counted as playable cells.
        for s,c in ((-1,(.02,.68,1,1)),(1,(1,.40,.045,1))):
            self.add_box(self.root,s*(W/2+2.2),0,.20,(1.25,1.25,.7),(.12,.17,.33,1))
            self.add_box(self.root,s*(W/2+2.2),0,1.36,(.30,.30,1.85),c)
            self.add_sphere(self.root,s*(W/2+2.2),0,2.43,scale=(.54,.54,.54),color=c)
        # Attached low poly floating crystals hovering below the magnetic platform.
        for x,y in [(-W/3,-H/3),(W/3,H/3),(-W/4,H/3),(W/4,-H/3)]:
            self.add_sphere(self.root,x,y,-2.35,scale=(1.6,1.25,.52),color=(.075,.15,.32,1))
        for x,y in [(-W/2-4,0),(W/2+4,0),(-W/3,-H/2-4),(W/3,H/2+4)]:
            self.add_sphere(self.root,x,y,-3.0,scale=(1.9,1.8,.7),color=(.11,.23,.34,1))
            self.add_sphere(self.root,x,y,-2.45,scale=(1.5,1.5,.22),color=(.19,.52,.44,1))

    def capture(self,event):
        key=(event.x,event.y)
        self._flash[key]=.35

    def update(self,dt):
        self._update_physics_objects(dt)
        self._time+=dt
        self.environment.update(dt)
        self._update_survival_hazards()
        for cell,(parent,halo,center,color) in self._interactive_nodes.items():
            charge=self.session.pad_cooldown.get(cell,0.)
            flash=max(0.,self._interactive_flash.get(cell,0.)-dt)
            self._interactive_flash[cell]=flash
            phase=self._time*2.2+cell[0]*.73+cell[1]*.17
            wave=.5+.5*math.sin(phase)
            halo.setScale(1+.08*wave+.16*flash)
            halo.setH(self._time*60)
            center.setZ(.18+.09*math.sin(phase))
            opacity=.45 if charge>0 else 1.
            center.setColor(*(min(1.,c*opacity+flash*.18) for c in color[:3]),1.)
        visible={(t['x'],t['y'],t['owner']) for t in self.session.traps}
        for key in list(self._trap_markers):
            if key not in visible:
                self._trap_markers.pop(key).removeNode()
        for x,y,owner in visible-self._trap_markers.keys():
            px,py=self.session.cell_center(x,y)
            col=(.03,.85,1.,1.) if owner==1 else (1.,.45,.08,1.)
            marker=self.add_ring(self.root,px,py,.75,major=.44,minor=.07,color=col)
            marker.setLightOff()
            self._trap_markers[(x,y,owner)]=marker
        for marker in self._trap_markers.values():
            marker.setH(self._time*75)
        for i,ring in enumerate(self.spinning):
            ring.setH(self._time*18*(1 if i%2 else -1))
        if not self._tiles:return
        for key,node in self._tiles.items():
            x,y=key
            owner=self.session.owner[y][x]
            target=BLUE if owner==1 else ORANGE if owner==2 else self.theme.floor
            current=self._color[key]
            alpha=min(1,dt*9)
            for i in range(3):current[i]+=(target[i]-current[i])*alpha
            flash=self._flash.get(key,0)
            if flash>0:
                flash=max(0,flash-dt)
                self._flash[key]=flash
                s=1+.07*(flash/.35)
                node.setScale(s,s,1+.25*(flash/.35))
            else:node.setScale(1)
            node.setColor(min(1,current[0]+flash*.20),
                          min(1,current[1]+flash*.27),min(1,current[2]+flash*.19),1)
            if owner:
                bright=(.02,.78,1,1) if owner==1 else (1,.39,.08,1)
                # Pulse only on capture to keep all 3D updates bounded.
                self._underlays[key].setColor(*(min(1,bright[i]+flash*.45) for i in range(3)),1)
            else:
                self._underlays[key].setColor(.14,.30,.42,1)

    def destroy(self):
        self.environment.destroy()
        self.root.removeNode()
