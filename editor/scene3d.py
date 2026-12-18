"""True perspective 3D authoring surface for the Color Territory game only.

Left-click on any tile to paint obstacles, props, scoring cells or spawn points.
Uses the exact ArenaVisual renderer as the game, so edit and play share geometry.
Every accepted edit is atomic JSON, reloadable by the 2D Studio and multiplayer.
"""
from __future__ import annotations
from game.ui.language import tr
import math
from pathlib import Path
from panda3d.core import Point3, Point2, WindowProperties, ClockObject, loadPrcFileData
from direct.showbase.ShowBase import ShowBase
from direct.task import Task
from game.ui.rtl_widgets import rtl_button, rtl_image
from editor.model import LevelDocument
from game.core.decor import DecorTransform, DEFAULT_LAYER, parse_layers
from game.territory.terrain import (TerrainSettings, TerrainCell, ALL_TOOLS,
                                    terrain_world_cell, BORDER)
from game.core.state import ArenaSpec,Match
from game.core.resources import read_config
from game.territory.arena import ArenaVisual
from game.player.robot import Robot

TOOLS=['block','erase','spawn_blue','spawn_orange','crystal','column','crate','bonus','clear_decor','speed_pad','paint_fountain']
LABELS=['مانع','پاک‌کردن','شروع آبی','شروع نارنجی','کریستال','ستون','جعبه','امتیاز دوبرابر','حذف شیء','سکوی سرعت','چشمهٔ رنگی']
KEY_LABELS=('۱','۲','۳','۴','۵','۶','۷','۸','۹','۰','G')
MESSAGES={
    'ready':'ابزار را انتخاب کنید؛ سپس روی خانه‌های میدان کلیک کنید',
    'paint':'برای طراحی روی کاشی کلیک کنید؛ نقشه خودکار ذخیره می‌شود',
    'unchanged':'تغییری ثبت نشد',
    'undo':'آخرین تغییر بازگردانده و ذخیره شد',
    'redo':'تغییر دوباره اعمال و ذخیره شد',
    'fire':'پیش‌نمایش انفجار آتش و دود',
}


class SceneEditor3D(ShowBase):
    """Interactive 3D editing; no universal-game-engine assumptions."""
    def __init__(self,path:Path):
        self.path=Path(path).resolve()
        self.doc=LevelDocument.load(self.path)
        self._last_map_stamp=self.path.stat().st_mtime_ns
        self._external_poll=0.0
        self.game_settings=read_config()
        # Tools require a wide viewport; configure this process before ShowBase.
        loadPrcFileData('', 'win-size 1480 830')
        super().__init__()
        self.disableMouse()
        from game.territory.pbr_pipeline import install_pbr
        self.pbr_pipeline=install_pbr(self,self.game_settings.get('graphics_quality','balanced'))
        self.tool='block';self.current_cell=None
        self.mode='paint'       # paint / select / move / rotate / scale / terrain
        self.terrain_tool='raise'
        self.terrain_radius=1
        self.terrain_strength=.65
        self.selected_object=None
        self.active_layer=DEFAULT_LAYER
        self.tree_page=0
        self.gizmo_axis='xy'
        self._drag_state=None
        self._preview_pose=None
        self._panel_controls=[]
        self.azimuth=0.;self.elevation=54.;self.distance=52.
        self.dragging=False;self.last_cell=None
        self.pressed=set()
        self._world_dirty=False
        self._rebuild_elapsed=0.0
        self._tool_buttons=[]
        self.world=None;self.marker=None
        props=WindowProperties();props.setTitle(tr('Behzad Color Studio 0.17.11.1 | ویرایش سه‌بعدی جنگ قلمرو رنگی'))
        self.win.requestProperties(props)
        self.camLens.setFar(400)
        self._build_world()
        self._build_hud()
        self.accept('mouse1',self._click)
        self.accept('mouse1-up',self._release)
        self.accept('wheel_up',lambda:self._zoom(-3.))
        self.accept('wheel_down',lambda:self._zoom(3.))
        for key,action in [('control-s',self.save),('control-z',self.undo),('control-y',self.redo),
                           ('escape',self.userExit),('f5',self.save),('r',self._toggle_rain),
                           ('f',self._test_fire),('j',self._test_grenade_particles),
                           ('k',self._test_claim_particles)]:
            self.accept(key,action)
        for i,key in enumerate('1234567890g'):
            self.accept(key,self.select,[TOOLS[i]] )
        for key,action in [('h',lambda:self.set_mode('terrain')),
                           ('minus',lambda:self.terrain_adjust(-1)),
                           ('equal',lambda:self.terrain_adjust(1)),
                           ('v',lambda:self.set_mode('select')),
                           ('t',lambda:self.set_mode('move')),
                           ('y',lambda:self.set_mode('rotate')),
                           ('u',lambda:self.set_mode('scale')),
                           ('p',lambda:self.set_mode('paint')),
                           ('x',lambda:self.set_axis('x')),
                           ('z',lambda:self.set_axis('z')),
                           ('b',self.assign_selected_layer),
                           ('l',self.next_layer),('n',self.add_layer),
                           ('delete',self.delete_selected),
                           ('[',lambda:self.change_page(-1)),(']',lambda:self.change_page(1))]:
            self.accept(key,action)
        for key in ('arrow_left','arrow_right','arrow_up','arrow_down','shift'):
            self.accept(key,self.pressed.add,[key]);self.accept(key+'-up',self.pressed.discard,[key])
        self.taskMgr.add(self._update,'scene3d-editor',sort=28)
        self._camera()

    def _build_world(self):
        for robot in getattr(self,'robots',{}).values():
            robot.release()  # stop GLB animations before rebuilding the editor scene
        if getattr(self,'particle_preview',None):
            self.particle_preview.clear();self.particle_preview=None
        if self.world:self.world.destroy()
        self.match=Match(ArenaSpec.from_dict(self.doc.data))
        self.world=ArenaVisual(self,self.match)
        from game.effects.paint import PaintFX
        self.particle_preview=PaintFX(self.world,ambient=False) if self.match.spec.particles_enabled else None
        self.robots={i:Robot(self.world,i,self.match.runners[i]) for i in (1,2)}
        # Crosshair highlights hovered cells and stays separate from map geometry.
        self.marker=self.world.add_ring(self.world.root,0,0,.92,major=.58,minor=.044,
                                        color=(1.,.93,.25,1.))
        self.marker.setLightOff();self.marker.hide()
        self._build_gizmo()
        self._sync_scene_visibility()
        self.current_cell=None
        if hasattr(self,'_panel_frame'):
            self._build_panel()

    def _build_hud(self):
        """Two rows of readable Persian controls; controls remain click/keyboard active."""
        self.buttons=[]
        self._tool_buttons=[]
        for i,(tool,caption) in enumerate(zip(TOOLS,LABELS)):
            row=i//6;col=i%6
            x=-1.43+col*.57
            z=.928-row*.119
            button=rtl_button(self.aspect2d,
                f'{KEY_LABELS[i]}  {caption}',x,z,
                lambda t=tool:self.select(t),width=.54,height=.094,
                selected=(tool==self.tool))
            self.buttons.append(button)
            self._tool_buttons.append((button,tool))
        self._status_img=None
        self._status('ready')
        self.help_top=rtl_image(self.aspect2d,
            'ابزارها: ۱ تا ۰ و G  |  حالت: P طراحی، H زمین، V انتخاب، T حرکت، Y چرخش، U مقیاس  |  فلش‌ها: دوربین',
            0,-.908,1.50,.034,color=(193,230,255,255))
        self.help_bottom=rtl_image(self.aspect2d,
            'H: زمین‌سازی  |  - / +: شعاع قلم‌مو  |  X و Z: محور حرکت  |  L: لایه بعدی  |  B: تخصیص',
            0,-.972,1.50,.029,color=(172,211,241,255))
        self._build_panel()

    def _status(self,detail=''):
        if not hasattr(self,'buttons'):
            return
        detail=MESSAGES.get(detail,detail)
        coord=('' if self.current_cell is None else
               f'  |  ستون {self.current_cell[0]+1}، ردیف {self.current_cell[1]+1}')
        caption=('ابزار '+LABELS[TOOLS.index(self.tool)] if self.mode=='paint'
                 else {'select':'انتخاب شیء','move':'جابجایی شیء',
                       'rotate':'چرخش شیء','scale':'مقیاس شیء',
                       'terrain':'زمین‌سازی پیرامونی'}[self.mode]) + coord + '  |  ' + detail
        if getattr(self,'_status_img',None) is not None:
            self._status_img.destroy()
        self._status_img=rtl_image(self.aspect2d,caption,0,-.818,1.5,.037,
                                   color=(255,236,165,255))

    def select(self,tool):
        if tool not in TOOLS:raise ValueError('Unknown 3D brush')
        self.tool=tool
        self.mode='paint'
        self._hide_gizmo()
        if hasattr(self,'_panel_frame'):self._build_panel()
        for button,kind in self._tool_buttons:
            button['frameColor']=(.045,.46,.60,.97) if kind==tool else (.095,.20,.35,.94)
        self._status('paint')

    def _zoom(self,change):
        self.distance=max(16.,min(120.,self.distance+change));self._camera()

    def _camera(self):
        az=math.radians(self.azimuth)
        el=math.radians(self.elevation)
        spread=self.distance*math.cos(el)
        self.camera.setPos(spread*math.sin(az),-spread*math.cos(az),self.distance*math.sin(el))
        self.camera.lookAt(0,0,.15)

    def mouse_cell(self):
        """Ray cast into the horizontal tile plane, independent of camera angle."""
        if not self.mouseWatcherNode.hasMouse():return None
        mouse=self.mouseWatcherNode.getMouse()
        # Ignore Panda GUI toolbar and bottom instruction strip.
        if mouse.getY()>.71 or mouse.getY()<-.74 or mouse.getX()>.94:return None
        near=Point3();far=Point3()
        if not self.camLens.extrude(mouse,near,far):return None
        near=self.render.getRelativePoint(self.camera,near)
        far=self.render.getRelativePoint(self.camera,far)
        delta=far-near
        if abs(delta.z)<1e-6:return None
        t=(.72-near.z)/delta.z
        if t<=0:return None
        hit=near+delta*t
        if not (-self.world.W/2<=hit.x<self.world.W/2 and
                -self.world.H/2<=hit.y<self.world.H/2):
            return None
        return self.match.world_cell(hit.x,hit.y)

    def mouse_terrain_cell(self):
        """Pick the exterior on its sculpted surface, never the claimable grid."""
        if not self.mouseWatcherNode.hasMouse():return None
        mouse=self.mouseWatcherNode.getMouse()
        if mouse.getY()>.71 or mouse.getY()<-.74 or mouse.getX()>.94:return None
        terrain=TerrainSettings.from_dict(self.doc.data.get('terrain'),
                            self.doc.data['width'],self.doc.data['height'])
        lookup=terrain.lookup()
        # A few heightfield projection refinements reduce apparent mouse offset
        # when the camera looks diagonally at a high hill.
        altitude=-1.12
        cell=None
        for attempt in range(4):
            point=self._mouse_plane(altitude)
            if point is None:return None
            new=terrain_world_cell(point.x,point.y,self.doc.data['width'],
                                   self.doc.data['height'],self.doc.data['tile_size'])
            if new is None:return None
            cell=new
            current=lookup.get(cell,TerrainCell(*cell))
            altitude=-1.12+current.height
        return cell

    def select_terrain_tool(self,tool):
        if tool not in ALL_TOOLS:raise ValueError('Unknown terrain tool')
        self.terrain_tool=tool
        self._build_panel()
        self._status('ابزار زمین انتخاب شد: '+tool)

    def terrain_adjust(self,step):
        if self.mode!='terrain':return
        self.terrain_radius=max(0,min(3,self.terrain_radius+step))
        self._build_panel()
        self._status(f'شعاع قلم‌مو: {self.terrain_radius}')

    def terrain_cell_paint(self,x,y):
        try:
            changed=self.doc.terrain_brush(x,y,self.terrain_tool,
                           self.terrain_radius,self.terrain_strength)
            if changed:
                self.doc.save(self.path)
                self._world_dirty=True
                self._status('تغییر ارتفاع/رنگ زمین ذخیره شد')
            return changed
        except (ValueError,OSError) as exc:
            self._status('خطای زمین: '+str(exc)[:65])
            return False

    def _mouse_plane(self, z):
        if not self.mouseWatcherNode.hasMouse():return None
        mouse=self.mouseWatcherNode.getMouse()
        near=Point3();far=Point3()
        if not self.camLens.extrude(mouse,near,far):return None
        near=self.render.getRelativePoint(self.camera,near)
        far=self.render.getRelativePoint(self.camera,far)
        delta=far-near
        if abs(delta.z)<1e-7:return None
        return near+delta*((z-near.z)/delta.z)

    def _click(self):
        if self.mode=='terrain':
            self.dragging=True
            self._apply_under_mouse()
            return
        if self.mode=='paint':
            self.dragging=True
            self._apply_under_mouse()
            return
        if not self.mouseWatcherNode.hasMouse():return
        mouse=self.mouseWatcherNode.getMouse()
        if mouse.getY()>.71 or mouse.getY()<-.74 or mouse.getX()>.94:return
        if self.selected_object is not None and self.mode in ('move','rotate','scale'):
            axis=self._gizmo_hit(mouse)
            if axis:
                self._begin_transform(axis)
                return
        cell=self.mouse_cell()
        if cell is None:return
        decorations={(o['x'],o['y']) for o in self.doc.data.get('objects',[])}
        if cell in decorations:
            if self.selected_object!=cell:
                self.choose_object(cell)
            elif self.mode in ('move','rotate','scale'):
                self._begin_transform(self.gizmo_axis if self.mode=='move' else 'uniform')
            return
        if self.mode=='move' and self.selected_object is not None:
            try:
                old=self.selected_object
                if self.doc.move_decoration(*old,*cell):
                    self.selected_object=cell
                    self.doc.save(self.path)
                    self._flush_rebuild(force=True)
                    self._status('شیء به خانهٔ جدید منتقل و ذخیره شد')
            except (ValueError,OSError) as exc:
                self._status(str(exc)[:68])

    def _release(self):
        if self.dragging:
            self.dragging=False;self.last_cell=None
            self._flush_rebuild()
        if self._drag_state is not None:
            initial=self._drag_state
            self._drag_state=None
            if self._preview_pose is not None:
                pose=self._preview_pose
                self._preview_pose=None
                try:
                    if self.doc.set_decoration(*initial['cell'], offset=pose.offset,
                                               yaw=pose.yaw, scale=pose.scale):
                        self.doc.save(self.path)
                        self._flush_rebuild(force=True)
                        self._status('تبدیل سه‌بعدی ذخیره شد؛ Ctrl+Z برای بازگشت')
                    else:
                        self._update_object_preview(initial['pose'])
                except (ValueError,OSError) as exc:
                    self._update_object_preview(initial['pose'])
                    self._status('تغییر اعمال نشد: '+str(exc)[:62])
            self._build_panel()

    def _apply_under_mouse(self):
        cell=(self.mouse_terrain_cell() if self.mode=='terrain' else self.mouse_cell())
        if cell is None or cell==self.last_cell:return
        self.last_cell=cell
        if self.mode=='terrain':self.terrain_cell_paint(*cell)
        else:self.paint_cell(*cell)

    def paint_cell(self,x,y):
        """A single editor operation, with undo and atomic save."""
        try:
            changed=self.doc.paint(x,y,self.tool,layer=self.active_layer)
            if changed:
                self.doc.save(self.path)
                # Rebuild at most once per editor frame / short painting burst.
                self._world_dirty=True
                if self.tool in ('clear_decor','erase','block') and self.selected_object==(x,y):
                    self.selected_object=None
                self._status('ذخیره شد: '+self.path.name)
            else:self._status('unchanged')
            return changed
        except (ValueError,OSError) as exc:
            self._status('خطا هنگام اعمال ابزار: '+str(exc)[:65]);return False

    def undo(self):
        if self.doc.undo():
            self._ensure_selection();self.doc.save(self.path);self._flush_rebuild(force=True);self._status('undo')

    def redo(self):
        if self.doc.redo():
            self._ensure_selection();self.doc.save(self.path);self._flush_rebuild(force=True);self._status('redo')

    def save(self):
        self.doc.save(self.path);self._flush_rebuild();self._status('ذخیره شد: '+self.path.name)

    def _layers(self):
        return parse_layers(self.doc.data.get('scene_layers'))

    def _objects(self):
        return sorted(self.doc.data.get('objects',[]),key=lambda o:(o.get('layer',DEFAULT_LAYER),o['y'],o['x']))

    def _ensure_selection(self):
        if self.selected_object not in {(o['x'],o['y']) for o in self._objects()}:
            self.selected_object=None
        if self.active_layer not in {l.name for l in self._layers()}:
            self.active_layer=DEFAULT_LAYER

    def _pose_at(self,cell):
        obj=next(o for o in self.doc.data['objects'] if (o['x'],o['y'])==cell)
        return DecorTransform.from_object(obj,tile_size=self.doc.data['tile_size'],
                                          layer_names=tuple(l.name for l in self._layers()))

    def _build_gizmo(self):
        self.gizmo=self.world.root.attachNewNode('selection_transform_gizmo')
        self._gizmo_tips={}
        # Red X / green Y / blue Z, real depth-tested geometry in the arena.
        for axis,vec,color in (('x',(1,0,0),(1.,.15,.18,1.)),
                               ('y',(0,1,0),(.18,1.,.34,1.)),
                               ('z',(0,0,1),(.24,.50,1.,1.))):
            offset=tuple(c*.59 for c in vec)
            dims=tuple(.80 if c else .064 for c in vec)
            self.world.add_box(self.gizmo,*offset,size=dims,color=color).setLightOff()
            self.world.add_sphere(self.gizmo,*(c*.99 for c in vec),
                                  scale=(.13,.13,.13),color=color).setLightOff()
            self._gizmo_tips[axis]=tuple(c*.99 for c in vec)
        self.world.add_ring(self.gizmo,0,0,.10,major=.72,minor=.035,
                            color=(1.,.78,.27,1.)).setLightOff()
        self.selection_ring=self.world.add_ring(self.world.root,0,0,.80,
                            major=.78,minor=.052,color=(1.,.78,.18,1.))
        self.selection_ring.setLightOff()
        self._hide_gizmo()

    def _hide_gizmo(self):
        if getattr(self,'gizmo',None):self.gizmo.hide()
        if getattr(self,'selection_ring',None):self.selection_ring.hide()

    def _sync_scene_visibility(self):
        layers={layer.name:layer for layer in self._layers()}
        for index,cell_kind in enumerate(self.match.spec.objects):
            cell=(cell_kind[0],cell_kind[1])
            pose=self._pose_at(cell)
            node=self.world.editor_object_nodes.get(cell)
            if node:
                (node.show if layers[pose.layer].visible else node.hide)()
        self._update_gizmo()

    def _update_gizmo(self):
        if self.selected_object is None or self.mode in ('paint','terrain'):
            self._hide_gizmo();return
        if self.selected_object not in self.world.editor_object_nodes:
            self._hide_gizmo();return
        pose=self._preview_pose or self._pose_at(self.selected_object)
        layer=next((l for l in self._layers() if l.name==pose.layer),None)
        if layer is None or not layer.visible:
            self._hide_gizmo();return
        cx,cy=self.match.cell_center(*self.selected_object)
        self.selection_ring.setPos(cx+pose.offset[0],cy+pose.offset[1],.73+pose.offset[2])
        self.selection_ring.show()
        if self.mode=='select':
            self.gizmo.hide();return
        self.gizmo.setPos(cx+pose.offset[0],cy+pose.offset[1],pose.offset[2]+.9*pose.scale)
        self.gizmo.setScale(.8 if self.mode=='rotate' else .7)
        self.gizmo.show()

    def _gizmo_hit(self,mouse):
        if self.gizmo.isHidden():return None
        closest=(.068,None)
        for axis,tip in self._gizmo_tips.items():
            world=self.render.getRelativePoint(self.gizmo,Point3(*tip))
            cam=self.camera.getRelativePoint(self.render,world)
            projected=Point2()
            if not self.camLens.project(cam,projected):continue
            # Correct for wide-screen aspect ratio when hit-testing screen distances.
            dist=math.hypot((mouse.x-projected.x)*self.getAspectRatio(),mouse.y-projected.y)
            if dist<closest[0]:closest=(dist,axis)
        return closest[1]

    def choose_object(self,cell):
        self.selected_object=cell
        self._update_gizmo();self._build_panel()
        self._status('شیء انتخاب شد؛ حالت حرکت/چرخش/مقیاس را فعال کنید')

    def set_mode(self,mode):
        if mode not in ('paint','select','move','rotate','scale','terrain'):
            raise ValueError('Unknown scene editing mode')
        self.mode=mode;self._drag_state=None;self._preview_pose=None
        if mode=='move':self.gizmo_axis='xy'
        self._update_gizmo();self._build_panel()
        self._status('در حاشیهٔ بیرونی قلم بکشید؛ میدان بازی تغییر نمی‌کند' if mode=='terrain' else
                     'برای ویرایش ابتدا شیء را از روی میدان یا فهرست انتخاب کنید')

    def set_axis(self,axis):
        if axis not in ('x','y','z','xy'):raise ValueError('Unknown gizmo axis')
        self.gizmo_axis=axis
        self._status('محور تبدیل: '+axis.upper())

    def _begin_transform(self,axis):
        if self.selected_object is None:return
        pose=self._pose_at(self.selected_object)
        layer=next(l for l in self._layers() if l.name==pose.layer)
        if layer.locked or not layer.visible:
            self._status('لایهٔ شیء قفل یا مخفی است')
            return
        if not self.mouseWatcherNode.hasMouse():return
        mouse=self.mouseWatcherNode.getMouse()
        cx,cy=self.match.cell_center(*self.selected_object)
        height=pose.offset[2]+.9*pose.scale
        self._drag_state=dict(cell=self.selected_object,pose=pose,
                              mouse=(mouse.x,mouse.y),axis=axis,
                              origin=self._mouse_plane(height),height=height)
        self._preview_pose=pose

    def _drag_preview(self):
        if not self.mouseWatcherNode.hasMouse():return
        state=self._drag_state
        mouse=self.mouseWatcherNode.getMouse()
        dx=mouse.x-state['mouse'][0];dy=mouse.y-state['mouse'][1]
        pose=state['pose']
        if self.mode=='rotate':
            angle=max(-360.,min(360.,round((pose.yaw+dx*210.)/5.)*5.))
            new=DecorTransform(pose.offset,angle,pose.scale,pose.layer)
        elif self.mode=='scale':
            scale=max(.25,min(3.,round((pose.scale+dx*2.5)/.05)*.05))
            new=DecorTransform(pose.offset,pose.yaw,round(scale,3),pose.layer)
        else:
            offset=list(pose.offset)
            if state['axis']=='z':
                offset[2]=max(-.25,min(3.,round((offset[2]+dy*3.)/.05)*.05))
            else:
                newpt=self._mouse_plane(state['height'])
                oldpt=state['origin']
                if oldpt is None or newpt is None:return
                delta=newpt-oldpt
                limit=self.doc.data['tile_size']*.45
                for index,delta_value,key in ((0,delta.x,'x'),(1,delta.y,'y')):
                    if state['axis'] in ('xy',key):
                        offset[index]=max(-limit,min(limit,round((offset[index]+delta_value)/.05)*.05))
            new=DecorTransform(tuple(round(v,4) for v in offset),pose.yaw,pose.scale,pose.layer)
        self._preview_pose=new
        self._update_object_preview(new)

    def _update_object_preview(self,pose):
        cell=self.selected_object
        if cell is None:return
        node=self.world.editor_object_nodes.get(cell)
        if node is None:return
        x,y=self.match.cell_center(*cell)
        node.setPos(x+pose.offset[0],y+pose.offset[1],pose.offset[2])
        node.setH(pose.yaw);node.setScale(pose.scale)
        self._update_gizmo()

    def next_layer(self):
        names=[l.name for l in self._layers()]
        self.active_layer=names[(names.index(self.active_layer)+1)%len(names)]
        self._build_panel();self._status('لایهٔ فعال: '+self.active_layer)

    def assign_selected_layer(self):
        if self.selected_object is None:
            self._status('ابتدا یک شیء را انتخاب کنید');return
        try:
            if self.doc.set_decoration(*self.selected_object,layer=self.active_layer):
                self.doc.save(self.path);self._flush_rebuild(force=True)
                self._status('لایهٔ شیء تغییر کرد و ذخیره شد')
        except (OSError,ValueError) as exc:
            self._status(str(exc)[:66])

    def add_layer(self):
        i=1
        existing={l.name for l in self._layers()}
        while f'لایه {i}' in existing:i+=1
        try:
            name=f'لایه {i}'
            self.doc.add_layer(name)
            self.active_layer=name
            self.doc.save(self.path)
            self._build_panel();self._status('لایهٔ تازه ایجاد شد: '+name)
        except (OSError,ValueError) as exc:self._status(str(exc)[:65])

    def toggle_layer(self,flag):
        layer=next(l for l in self._layers() if l.name==self.active_layer)
        value=not getattr(layer,flag)
        try:
            self.doc.set_layer(layer.name,**{flag:value})
            self.doc.save(self.path)
            self._sync_scene_visibility();self._build_panel()
            self._status('وضعیت لایه ذخیره شد: '+layer.name)
        except (OSError,ValueError) as exc:self._status(str(exc)[:65])

    def delete_selected(self):
        if self.selected_object is None:return
        try:
            if self.doc.paint(*self.selected_object,'clear_decor'):
                self.selected_object=None
                self.doc.save(self.path);self._flush_rebuild(force=True)
                self._status('شیء انتخاب‌شده حذف شد')
        except (OSError,ValueError) as exc:self._status(str(exc)[:65])

    def change_page(self,step):
        count=len(self._objects())
        self.tree_page=max(0,min(max(0,(count-1)//5),self.tree_page+step))
        self._build_panel()

    def _build_panel(self):
        """On-screen, real interactive object hierarchy and layer controls."""
        from direct.gui.DirectGui import DirectFrame
        if not hasattr(self,'_panel_frame'):
            self._panel_frame=DirectFrame(parent=self.aspect2d,
                frameSize=(-.42,.42,-.73,.73),frameColor=(.022,.063,.12,.93),
                pos=(1.35,0,0))
        for control in self._panel_controls:control.destroy()
        self._panel_controls=[]
        def label(text,z,color=(221,237,255,255)):
            self._panel_controls.append(rtl_image(self.aspect2d,text,1.35,z,.39,.029,color=color))
        def button(text,x,z,fn,width=.23,selected=False):
            self._panel_controls.append(rtl_button(self.aspect2d,text,x,z,fn,
                                    width=width,height=.071,selected=selected))
        if self.mode=='terrain':
            self._build_terrain_panel(label,button)
            return
        label('اشیای صحنه و لایه‌ها',.657,color=(73,217,255,255))
        for x,caption,mode in ((1.045,'انتخاب','select'),(1.25,'حرکت','move'),
                               (1.46,'چرخش','rotate'),(1.66,'مقیاس','scale')):
            button(caption,x,.555,lambda m=mode:self.set_mode(m),width=.20,selected=self.mode==mode)
        if self.selected_object is None:
            label('شیء انتخاب نشده است',.452)
            label('روی شیء یا نام آن کلیک کنید',.357)
        else:
            obj=next((o for o in self._objects() if (o['x'],o['y'])==self.selected_object),None)
            if obj is not None:
                pose=self._pose_at(self.selected_object)
                label(f"{obj['kind']}  |  ({obj['x']+1},{obj['y']+1})",.452)
                label(f'زاویه {pose.yaw:g}°  |  مقیاس {pose.scale:.2f}',.357)
        layer=next(l for l in self._layers() if l.name==self.active_layer)
        label('لایه فعال: '+self.active_layer,.257,color=(253,217,132,255))
        button('لایه بعدی',1.065,.155,self.next_layer,width=.235)
        button('تخصیص',1.335,.155,self.assign_selected_layer,width=.235)
        button('لایه جدید',1.60,.155,self.add_layer,width=.235)
        button('پنهان' if layer.visible else 'نمایش',1.13,.065,
               lambda:self.toggle_layer('visible'),width=.29)
        button('قفل' if not layer.locked else 'بازکردن قفل',1.51,.065,
               lambda:self.toggle_layer('locked'),width=.32)
        objects=self._objects()
        label(f'فهرست اشیا ({len(objects)})',-.045,color=(73,217,255,255))
        self.tree_page=min(self.tree_page,max(0,(len(objects)-1)//5))
        for index,obj in enumerate(objects[self.tree_page*5:self.tree_page*5+5]):
            cell=(obj['x'],obj['y'])
            tag={'crystal':'کریستال','column':'ستون','crate':'جعبه'}[obj['kind']]
            cap=f'{tag}  {obj["x"]+1}:{obj["y"]+1}  |  {obj.get("layer",DEFAULT_LAYER)}'
            button(cap,1.35,-.135-index*.097,lambda c=cell:self.choose_object(c),
                   width=.75,selected=cell==self.selected_object)
        button('قبلی',1.055,-.665,lambda:self.change_page(-1),width=.20)
        button('زمین‌سازی',1.35,-.665,lambda:self.set_mode('terrain'),width=.35)
        button('بعدی',1.65,-.665,lambda:self.change_page(1),width=.20)

    def _build_terrain_panel(self,label,button):
        label('زمین‌سازی حاشیهٔ میدان',.645,color=(73,217,255,255))
        button('بازگشت به اشیا',1.35,.548,lambda:self.set_mode('select'),width=.68)
        labels={'raise':'بالابردن','lower':'پایین‌بردن','smooth':'هموارکردن',
                'flatten':'تخت‌کردن','reset':'بازنشانی','grass':'چمن',
                'rock':'سنگ','sand':'شن','road':'جاده','water':'آب / رود'}
        for i,tool in enumerate(ALL_TOOLS):
            x=1.15 if i%2==0 else 1.55
            z=.437-(i//2)*.151
            button(labels[tool],x,z,lambda t=tool:self.select_terrain_tool(t),
                   width=.34,selected=tool==self.terrain_tool)
        label(f'شعاع قلم‌مو: {self.terrain_radius} خانه',-.365)
        button('−',1.16,-.458,lambda:self.terrain_adjust(-1),width=.31)
        button('+',1.56,-.458,lambda:self.terrain_adjust(1),width=.31)
        label(f'قدرت تغییر ارتفاع: {self.terrain_strength:g}',-.565)
        label('فقط بیرون میدان | ذخیرهٔ خودکار',-.668,color=(252,207,134,255))

    def _toggle_rain(self):
        data=self.doc.data['scene_settings'].copy() if 'scene_settings' in self.doc.data else {}
        from game.territory.scene_settings import SceneSettings
        scene=SceneSettings.from_dict(data)
        data=scene.to_dict();data['rain_enabled']=not scene.rain_enabled
        self.doc.update_properties(scene_settings=data)
        self.doc.save(self.path);self._build_world();self._status('باران '+('روشن' if data['rain_enabled'] else 'خاموش'))

    def _test_fire(self):
        # Visual preview only: never mutate the gameplay/score state.
        x,y=(0.,0.) if not self.current_cell else self.match.cell_center(*self.current_cell)
        self.world.environment.cinematic.blast(x,y,1)
        self._status('fire')

    def _test_claim_particles(self):
        """Preview map-defined paint sprites, without altering capture/score."""
        if self.particle_preview:
            x,y=(0.,0.) if not self.current_cell else self.match.cell_center(*self.current_cell)
            self.particle_preview.burst(x,y,1)
            self._status('پیش‌نمایش رنگ؛ بدون تغییر قوانین بازی')

    def _test_grenade_particles(self):
        """Preview grenade visuals only; no grenade, health or network mutation."""
        if self.particle_preview:
            x,y=(0.,0.) if not self.current_cell else self.match.cell_center(*self.current_cell)
            self.particle_preview.grenade_detonation(x,y,1)
            self._status('پیش‌نمایش بمب؛ بدون کاهش جان')

    def _flush_rebuild(self,force=False):
        # Batch repeated brush edits; never reconstruct a whole Panda scene per click.
        if self._world_dirty or force:
            self._world_dirty=False
            self._rebuild_elapsed=0.0
            self._build_world()

    def _reload_external_map(self,dt):
        """Reflect material edits saved from Studio into an open 3D viewport.

        Never overwrite an unfinished gizmo drag or 3D paint stroke. A malformed
        external document stays out of the running scene until fixed.
        """
        self._external_poll+=dt
        if self._external_poll<.70:return
        self._external_poll=0.0
        if self.dragging or self._drag_state is not None or self.doc.dirty:return
        try:stamp=self.path.stat().st_mtime_ns
        except OSError:return
        if stamp==self._last_map_stamp:return
        try:incoming=LevelDocument.load(self.path)
        except (ValueError,OSError,KeyError,TypeError):return
        self._last_map_stamp=stamp
        if incoming.data == self.doc.data:return
        # An external edit is a new validated state, not an operation on this
        # editor's own local undo stack.
        self.doc=incoming
        self._ensure_selection()
        self._build_world()
        self._build_panel()
        self._status('تغییرات متریال/نقشه از پنجرهٔ اصلی بارگذاری شد')

    def _update(self,task):
        dt=min(.075,max(0.,ClockObject.getGlobalClock().getDt()))
        rotate=85*dt
        if 'arrow_left' in self.pressed:self.azimuth-=rotate
        if 'arrow_right' in self.pressed:self.azimuth+=rotate
        if 'arrow_up' in self.pressed:self.elevation=min(79.,self.elevation+rotate)
        if 'arrow_down' in self.pressed:self.elevation=max(24.,self.elevation-rotate)
        if any(k in self.pressed for k in ('arrow_left','arrow_right','arrow_up','arrow_down')):
            self._camera()
        self._rebuild_elapsed+=dt
        self._reload_external_map(dt)
        if self._world_dirty and self._rebuild_elapsed>=.095:
            self._flush_rebuild()
        cell=(self.mouse_terrain_cell() if self.mode=='terrain' else self.mouse_cell())
        if cell!=self.current_cell:
            self.current_cell=cell
            if cell is not None:
                x,y=self.match.cell_center(*cell)
                if self.mode=='terrain':
                    terrain=TerrainSettings.from_dict(self.doc.data.get('terrain'),
                                      self.doc.data['width'],self.doc.data['height'])
                    z=-1.02+terrain.lookup().get(cell,TerrainCell(*cell)).height
                else:z=.88
                self.marker.setPos(x,y,z);self.marker.show()
            else:self.marker.hide()
        if self.dragging:self._apply_under_mouse()
        if self._drag_state is not None:self._drag_preview()
        # Preview runs the same bounded prop solver without changing player rules.
        self.match.physics.step(dt)
        self.world.update(dt)
        if self.particle_preview:self.particle_preview.update(dt)
        for robot in self.robots.values():robot.update(dt,self.match.elapsed)
        return Task.cont

    def destroy(self):
        if getattr(self,'particle_preview',None):
            self.particle_preview.clear();self.particle_preview=None
        for robot in getattr(self,'robots',{}).values():
            robot.release()
        if self.world:
            self.world.destroy();self.world=None
        if getattr(self,'_status_img',None):self._status_img.destroy()
        for widget in getattr(self,'_panel_controls',[]):widget.destroy()
        if getattr(self,'_panel_frame',None):self._panel_frame.destroy()
        super().destroy()


def main(path):
    app=SceneEditor3D(Path(path))
    try:app.run()
    finally:app.destroy()
