"""High-detail procedural ocean, live GLSL lighting, with reliable CPU fallback.

Wave geometry is split into four tessellated strips around the physical arena.
Fast path: GLSL Gerstner displacement + two flowing periodic normal maps,
Fresnel sky reflection, directional sun glitter, and animated wave-crest foam.
Fallback: CPU vertex displacement and dynamic light-weight crest coloring.
No external renderer/Internet; water never affects game collisions.
"""
from __future__ import annotations
import math
from game.territory.water_settings import WaterSettings,PALETTES,rgb,gerstner_height,gerstner_height_gradient
from game.core.resources import resource


def wave_height(x, y, t, amplitude=.23):
    """Backwards-compatible API for prior water regression tests."""
    return gerstner_height(x,y,t,WaterSettings(amplitude=amplitude))


def wave_color(height, neon, t, x, y):
    cfg=WaterSettings(palette='neon' if neon else 'ocean')
    return _fallback_color(height,x,y,t,cfg)


def _fallback_color(height, x, y, t, config, grad_x=0., grad_y=0., shore=0.):
    """Lit deep-blue fallback, not a white untextured shader-failure surface.

    A simplified lighting model uses the slope of each physically-moving wave
    plus subtle, mobile crest/foam and a sun direction.  This never requires
    GLSL.  The flow-detail texture adds high-frequency ripples in fixed-function
    rendering when the graphics driver cannot compile the advanced shader.
    """
    deep_hex, middle_hex, foam_hex = PALETTES[config.palette]
    deep, middle, foam_color = rgb(deep_hex), rgb(middle_hex), rgb(foam_hex)
    amplitude=max(.01,config.amplitude)
    crest=max(0.,min(1.,.5+height/(2*amplitude)))
    normal_length=math.sqrt(1.+grad_x*grad_x+grad_y*grad_y)
    nx, ny, nz=-grad_x/normal_length,-grad_y/normal_length,1./normal_length
    directional=max(0.,nx*(-.36)+ny*.42+nz*.83)
    # Gentle blue sky reflection based on surface orientation, not pure white.
    fresnel=(1.-max(.0,nz))**2.5
    tint=.22+.54*crest+.14*directional
    r=[deep[i]*(1-tint)+middle[i]*tint for i in range(3)]
    for i in range(3):
        r[i]*=(.76+.24*directional)
        r[i]=r[i]*(1-.25*fresnel*config.reflectivity)+(.39,.58,.75)[i]*(fresnel*.25*config.reflectivity)
    ripple=max(0.,math.sin(x*1.7+y*.94-t*2.15+math.sin(y*.37+t*.41)))*.65
    crest_strength=max(0.,crest-config.foam_threshold)
    # A small band of moving foam touches the arena edge; avoid bathing
    # the entire ocean in white texture or excessively bright hard glints.
    foam=min(.62,(crest_strength*.84+max(0.,normal_length-1.06)*.55
                   +ripple*.055+max(0.,min(1.,shore))*.15*config.shore_foam)*config.foam)
    glint=max(0.,nx*(-.44)+ny*.25+nz*.86)**(24+80*config.roughness) \
          *config.sparkle*(.035+.06*(1.-config.roughness))
    r=[min(.92, max(.018,r[i]*(1-foam)+foam_color[i]*foam+glint)) for i in range(3)]
    return (*r,config.opacity)


class WaterSystem:
    def __init__(self,arena,*,enabled=True):
        self.arena=arena
        self.root=arena.root.attachNewNode('physically_styled_ocean')
        self.enabled=bool(enabled)
        self.settings=arena.spec.water_settings
        self.neon=arena.theme.key=='neon_city'
        self.level=-2.10
        self.clock=0.
        self.accumulator=0.
        self.meshes=[]
        self.mesh_paths=[]
        self._visual_probe=None
        self.shader_active=False
        self.shader_error=None
        if not self.enabled:
            self.root.hide()
            return
        W,H=arena.W,arena.H
        # Enough ocean to cover the camera's distant horizon, no overlap of strips.
        gap=1.9;extent=self.settings.extent
        wx,hy=W/2+gap,H/2+gap
        quality=str(arena.base.game_settings.get('graphics_quality','balanced')).lower()
        step=self.settings.mesh_step*(.78 if quality=='high' else 1.15)
        sections=((-wx-extent,-hy-extent,-wx,hy+extent),
                  (wx,-hy-extent,wx+extent,hy+extent),
                  (-wx,-hy-extent,wx,-hy),
                  (-wx,hy,wx,hy+extent))
        self.sections=sections
        self.mesh_step=step
        # If user disables shader in editor, consistently select mesh fallback.
        if self.settings.shader:
            self._try_shader(wx,hy)
        for index,area in enumerate(sections):
            self._make_strip(index,*area,step)
        # A shader can be created successfully but FAIL to compile only when
        # the graphics driver first draws it.  Inspect the REAL framebuffer
        # once and downgrade automatically if it produces the all-white ocean.
        if self.shader_active:
            try:
                self._visual_probe=arena.base.taskMgr.doMethodLater(
                    .65,self._shader_health_probe,'ocean-visual-probe-'+str(id(self)))
            except AttributeError:
                pass

    def _try_shader(self,wx,hy):
        from panda3d.core import Shader,Vec3,Vec4,Texture
        from game.ui.textures import ui_texture
        s=self.settings
        try:
            vert=open(resource('assets','shaders','ocean.vert'),encoding='utf-8').read()
            frag=open(resource('assets','shaders','ocean.frag'),encoding='utf-8').read()
            shader=Shader.make(Shader.SL_GLSL,vert,frag)
            self.root.setShader(shader)
            tex=ui_texture('textures','ocean_normal.png')
            tex.setWrapU(Texture.WMRepeat)
            tex.setWrapV(Texture.WMRepeat)
            self.root.setShaderInput('oceanNormal',tex)
            self.root.setShaderInput('waterA',Vec4(s.amplitude,s.wavelength,s.wave_speed,s.choppiness))
            self.root.setShaderInput('waterB',Vec4(math.radians(s.direction),s.detail,s.roughness,s.reflectivity))
            self.root.setShaderInput('waterC',Vec4(s.normal_strength,s.foam,s.foam_threshold,s.sparkle))
            self.root.setShaderInput('waterD',Vec4(s.opacity,s.shore_foam,s.depth_tint,0))
            colors=PALETTES[s.palette]
            self.root.setShaderInput('waterDeep',Vec3(*rgb(colors[0])))
            self.root.setShaderInput('waterMid',Vec3(*rgb(colors[1])))
            self.root.setShaderInput('waterCrest',Vec3(*rgb(colors[2])))
            self.root.setShaderInput('waterBounds',Vec4(wx,hy,1.,s.extent))
            self.root.setShaderInput('waterTime',0.)
            self.root.setShaderInput('waterCamera',Vec3(0,0,35))
            self.shader_active=True
        except Exception as exc:
            self.shader_error=str(exc)
            self.root.clearShader()
            self.shader_active=False
            print('Water shader unavailable, selecting animated CPU ocean:',exc)

    def _make_strip(self,index,x0,y0,x1,y1,resolution):
        from panda3d.core import (Geom, GeomNode, GeomVertexData,
            GeomVertexFormat,GeomVertexWriter,GeomTriangles,TransparencyAttrib)
        columns=max(2,math.ceil((x1-x0)/resolution))
        rows=max(2,math.ceil((y1-y0)/resolution))
        data=GeomVertexData('ocean_surface',GeomVertexFormat.getV3n3c4t2(),Geom.UHDynamic)
        position=GeomVertexWriter(data,'vertex')
        normal=GeomVertexWriter(data,'normal')
        color=GeomVertexWriter(data,'color')
        tex=GeomVertexWriter(data,'texcoord')
        samples=[]
        for j in range(rows+1):
            for i in range(columns+1):
                x=x0+(x1-x0)*i/columns;y=y0+(y1-y0)*j/rows
                samples.append((x,y))
                h,gx,gy=gerstner_height_gradient(x,y,0,self.settings)
                position.addData3f(x,y,self.level+(0. if self.shader_active else h))
                n=math.sqrt(1+gx*gx+gy*gy)
                normal.addData3f(-gx/n,-gy/n,1/n)
                # CRITICAL: never use (1,1,1,1) as the only water vertex color.
                # If a GPU rejects the fragment shader, Panda may draw the
                # unshaded vertices; colors must remain ocean blue.
                color.addData4f(*_fallback_color(h,x,y,0,self.settings,gx,gy,self._shore_factor(x,y)))
                tex.addData2f(x*.11,y*.11)
        tris=GeomTriangles(Geom.UHStatic)
        for j in range(rows):
            for i in range(columns):
                a=j*(columns+1)+i
                tris.addVertices(a,a+1,a+columns+1)
                tris.addVertices(a+1,a+columns+2,a+columns+1)
        tris.closePrimitive()
        geom=Geom(data);geom.addPrimitive(tris)
        node=GeomNode('ocean_strip_'+str(index));node.addGeom(geom)
        path=self.root.attachNewNode(node)
        path.setTwoSided(True)
        path.setLightOff()
        if not self.shader_active:
            self._apply_fallback_texture(path)
        if self.settings.opacity<.999:
            path.setTransparency(TransparencyAttrib.MAlpha)
            path.setDepthWrite(False)
        self.meshes.append((node,samples))
        self.mesh_paths.append(path)

    def _apply_fallback_texture(self,path):
        """Provide fine-scale moving wave glints even without GLSL support."""
        try:
            from panda3d.core import Texture
            from game.ui.textures import ui_texture
            texture=ui_texture('textures','ocean_detail.png')
            texture.setWrapU(Texture.WMRepeat)
            texture.setWrapV(Texture.WMRepeat)
            path.setTexture(texture,1)
        except Exception as exc:
            # Vertex colors and live mesh waves still render when texture I/O
            # fails; a texture must never make the whole ocean disappear.
            print('[OCEAN] CPU detail texture unavailable:',exc)

    def force_cpu_fallback(self,reason='GPU ocean failed visual integrity check'):
        """Disable unreliable GLSL without losing animated water or settings."""
        if not self.enabled or not self.shader_active:
            return False
        print('[OCEAN] Switching to animated CPU water:',reason,flush=True)
        self.shader_error=str(reason)
        self.root.clearShader()
        self.shader_active=False
        # Shader waves were densely tessellated for GPU displacement.  Retessellate
        # a little more coarsely for CPU rendering so animation needn't stall
        # the whole game on low-end Windows laptops. Fine detail comes from
        # the moving albedo map and per-vertex normal/color calculation.
        for path in self.mesh_paths:
            path.removeNode()
        self.meshes.clear()
        self.mesh_paths.clear()
        cpu_step=max(self.mesh_step*1.35,2.15)
        for index,area in enumerate(self.sections):
            self._make_strip(index,*area,cpu_step)
        self.accumulator=0.

        return True

    def _shader_health_probe(self,task):
        self._visual_probe=None
        if not self.shader_active or not self.enabled:
            return task.done
        try:
            from game.core.visual_check import capture_framebuffer,white_ocean_detected
            image=capture_framebuffer(self.arena.base)
            if white_ocean_detected(image):
                self.force_cpu_fallback('Water rendered as featureless white on this GPU')
        except Exception as exc:
            # A screenshot error must not terminate an otherwise running match.
            print('[OCEAN] Unable to verify shader health:',exc)
        return task.done

    def _shore_factor(self,x,y):
        # Bounded splash-foam hint nearest the floating arena edges only.
        dx=max(0.,abs(x)-self.arena.W*.5)
        dy=max(0.,abs(y)-self.arena.H*.5)
        distance=math.hypot(dx,dy)
        return max(0.,min(1.,(6.5-distance)/4.5))

    def _update_cpu_geometry(self):
        from panda3d.core import GeomVertexRewriter,TextureStage
        s=self.settings
        for (node,samples),path in zip(self.meshes,self.mesh_paths):
            data=node.modifyGeom(0).modifyVertexData()
            vertex=GeomVertexRewriter(data,'vertex')
            normal=GeomVertexRewriter(data,'normal')
            color=GeomVertexRewriter(data,'color')
            for x,y in samples:
                h,gx,gy=gerstner_height_gradient(x,y,self.clock,s)
                length=math.sqrt(1.+gx*gx+gy*gy)
                vertex.setData3f(x,y,self.level+h)
                normal.setData3f(-gx/length,-gy/length,1./length)
                color.setData4f(*_fallback_color(h,x,y,self.clock,s,gx,gy,self._shore_factor(x,y)))
            path.setTexOffset(TextureStage.getDefault(),self.clock*.006,self.clock*.009)

    def update(self,dt):
        if not self.enabled:return
        self.clock+=max(0.,min(.1,dt))
        if self.shader_active:
            from panda3d.core import Vec3
            self.root.setShaderInput('waterTime',self.clock)
            camera=self.arena.base.camera.getPos(self.arena.root)
            self.root.setShaderInput('waterCamera',Vec3(camera.x,camera.y,camera.z))
            return
        self.accumulator+=max(0.,min(.1,dt))
        if self.accumulator<1/self.settings.animation_fps:return
        self.accumulator=0.
        self._update_cpu_geometry()

    def destroy(self):
        if self._visual_probe is not None:
            try:self.arena.base.taskMgr.remove(self._visual_probe)
            except (AttributeError,TypeError):pass
        self.mesh_paths.clear()
        self.meshes.clear()
        self.root.removeNode()
