"""Optional runtime lighting and GPU post-process, never part of match simulation.

Bloom is best-effort and high-tier only. A failed post-process must not make
PBR characters black, override the ocean shader or crash the game.
"""
from __future__ import annotations
from math import isfinite
from game.territory.cinematic_settings import cinematic_frame


class CinematicLighting:
    def __init__(self, arena, sky_dome=None):
        self.arena=arena
        self.settings=arena.spec.cinematic_settings
        self.scene=arena.spec.scene_settings
        self.sky_dome=sky_dome
        self.elapsed=0.
        self.filters=None
        self.bloom_active=False
        self.last_frame=None
        if not self.settings.enabled:return
        self._apply()
        quality=str(arena.base.game_settings.get('graphics_quality','balanced')).lower()
        if quality=='high' and self.settings.bloom_enabled and self.settings.bloom_intensity>0:
            self._setup_bloom()

    def _setup_bloom(self):
        try:
            from direct.filter.CommonFilters import CommonFilters
            if not getattr(self.arena.base,'win',None) or not getattr(self.arena.base,'cam',None):return
            fx=CommonFilters(self.arena.base.win,self.arena.base.cam)
            # CommonFilters.setBloom returns false on unsupported drivers.
            result=fx.setBloom(blend=(0.25,0.35,0.25,0.0),
                                mintrigger=.65,maxtrigger=1.,
                                desat=.55,intensity=self.settings.bloom_intensity,
                                size='small')
            if result is False:
                fx.cleanup()
            else:
                self.filters=fx;self.bloom_active=True
        except Exception as exc:
            self.bloom_active=False
            try:fx.cleanup()
            except (NameError,AttributeError,RuntimeError):pass
            print('[BCT] Optional cinematic bloom unavailable:',exc)

    def _apply(self):
        arena=self.arena;settings=self.settings
        hour=(settings.time_hour+24.*self.elapsed/settings.cycle_seconds if settings.cycle_enabled
              else settings.time_hour)
        frame=cinematic_frame(settings,hour,arena.theme.haze[:3])
        self.last_frame=frame
        amb,sun,fill=arena.scene_lights
        sc=self.scene;theme=arena.theme
        amb.setColor(tuple(min(1.65,theme.ambient[i]*sc.ambient_intensity*frame['ambient'])
                           for i in range(3))+(1.,))
        sun.setColor(tuple(min(1.8,theme.sun[i]*sc.sun_intensity*frame['direct']*frame['warmth'][i])
                           for i in range(3))+(1.,))
        fill.setColor(tuple(min(1.8,theme.fill[i]*sc.fill_intensity*frame['fill'])
                            for i in range(3))+(1.,))
        arena.sun_node.setHpr(frame['sun_heading'],-frame['sun_elevation'],0.)
        if self.sky_dome:
            self.sky_dome.setColorScale(*frame['sky'],1.)
        if arena.scene_fog is not None:
            arena.scene_fog.setColor(*frame['haze'])
            arena.scene_fog.setExpDensity(min(.03,sc.fog_density*settings.haze_strength))

    def update(self,dt):
        if not self.settings.enabled:return
        if type(dt) not in (float,int) or not isfinite(dt) or dt<0:return
        if self.settings.cycle_enabled:
            # LAN guests receive match.elapsed from the host. The decorative
            # clock must follow that authoritative timer, not local arrival
            # time (which differs by network latency or a paused game).
            if hasattr(self.arena.base,'network_mode'):
                authoritative=self.arena.session.elapsed
                if type(authoritative) in (int,float) and isfinite(authoritative) and authoritative>=0:
                    self.elapsed=float(authoritative)%self.settings.cycle_seconds
            else:
                # F7 editor preview has no running match clock.
                self.elapsed=(self.elapsed+min(float(dt),.25))%self.settings.cycle_seconds
            self._apply()

    def destroy(self):
        if self.filters is not None:
            try:self.filters.cleanup()
            except (RuntimeError,AttributeError):pass
            self.filters=None
        self.bloom_active=False
