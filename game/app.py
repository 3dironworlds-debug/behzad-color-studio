"""Executable application, local two-player showcase of gameplay and rendering."""
from __future__ import annotations
from game.ui.language import tr, language, remember_language, set_language
from panda3d.core import loadPrcFileData
loadPrcFileData('', '\n'.join([
    'window-title Behzad Color Territory',
    'win-size 1440 900',
    'sync-video 1',
    'show-frame-rate-meter 0',
    'framebuffer-multisample 1',
    'multisamples 4',
    'texture-minfilter linear-mipmap-linear',
    'audio-library-name p3openal_audio',
]))

from direct.showbase.ShowBase import ShowBase
from direct.task import Task
from panda3d.core import ClockObject, WindowProperties, Filename
from game.core.resources import read_level, read_config, resource
from game.ai.opponent import TerritoryBot
from game.core.state import Match
from game.territory.arena import ArenaVisual
from game.player.robot import Robot
from game.camera.rig import CameraRig
from game.effects.paint import PaintFX
from game.effects.grenade_visual import GrenadeVisuals
from game.effects.special_visual import SpecialPowerVisuals
from game.ui.lobby import LobbySelection
from dataclasses import replace
from game.network.lan import LanSession, LanDiscovery, local_ipv4_addresses
from game.network.ready import RoomReady, checked_ready
from game.core.benchmark import FrameTiming
from game.core.optimization import CpuLoopSampler, runtime_diagnostics
from time import perf_counter
from pathlib import Path
from datetime import datetime
from game.network.protocol import (level_data, input_message, validated_input, validated_ability_input, validated_grenade_input, apply_snapshot, SmoothPlayers)
from game.core.state import ArenaSpec, CaptureEvent
from game.core.modes import MatchRules
from game.ui.interface import Interface
from game.audio.lifecycle import silence_app

FIXED_STEP=1/60

class BehzadColorTerritory(ShowBase):
    def __init__(self, level_path=None):
        self._shutdown_done=False
        self._game_destroy_called=False
        super().__init__()
        self.disableMouse()
        self.setBackgroundColor(.095,.13,.27,1)
        self.game_settings=read_config()
        from game.territory.pbr_pipeline import install_pbr
        self.pbr_pipeline=install_pbr(self,self.game_settings.get('graphics_quality','balanced'))
        self.level_path=level_path
        self.lobby=LobbySelection.discover(level_path)
        self.music=None
        self.music_muted=False
        self.effects={}
        self.match=None
        self.ai=None
        self.world=None
        self.runners={}
        self.particles=None
        self.grenade_visuals=None
        self.special_visuals=None
        self.camrig=None
        self.running=False
        self.help_origin='menu'
        self.accumulator=0.0
        self.network_mode='local'
        self.net=None
        self.discovery=None
        self.net_status=''
        self.lan_ready=RoomReady()
        self.frame_timing=FrameTiming()
        self.cpu_profile=CpuLoopSampler()
        self.peer_connected=False
        self.peer_name=''
        self.remote_input=(0.,0.)
        self._net_tx_accumulator=0.
        self._remote_bomb=False
        self._remote_grenade=False
        self._remote_ability=None
        self._remote_ability_queue=[]
        self._last_client_input=None
        self.smoother=SmoothPlayers()
        self.keys=set()
        # Keep the soundtrack unopened until the UI and controls are ready;
        # even a partial-init failure must not leave an audio stream running.
        try:
            self._setup_input()
            self.ui=Interface(self)
            self._setup_audio()
            self.taskMgr.add(self._profiled_tick,'color-territory-main-loop',sort=30)
            self.accept('window-event',self._on_window_event)
            props=WindowProperties()
            props.setTitle(tr('Behzad Color Territory 0.17.11.2 | جنگ قلمرو رنگی بهزاد'))
            self.win.requestProperties(props)
        except Exception:
            self._shutdown_resources()
            raise

    def _setup_input(self):
        for key in ('w','a','s','d','arrow_up','arrow_down','arrow_left','arrow_right'):
            self.accept(key,self._key_down,[key])
            self.accept(key+'-up',self._key_up,[key])
        self.accept('p',self.toggle_pause)
        self.accept('escape',self._escape)
        self.accept('c',self._camera)
        self.accept('wheel_up',self._zoom,[-.075])
        self.accept('wheel_down',self._zoom,[.075])
        self.accept('f11',self._toggle_fullscreen)
        # Powers are mouse-only; movement and global shortcuts remain on keys.
        self.accept('m',self._toggle_music)
        self.accept('f8',self._toggle_fps)
        self.accept('f9',self._toggle_frame_recording)
        self.accept('f10',self._save_frame_report)

    def _key_down(self,key):self.keys.add(key)
    def _key_up(self,key):self.keys.discard(key)
    def _camera(self):
        if self.camrig:self.camrig.cycle()
    def _zoom(self,by):
        if self.camrig:self.camrig.zoom(by)
    def _toggle_fullscreen(self):
        p=WindowProperties()
        p.setFullscreen(not self.win.getProperties().getFullscreen())
        self.win.requestProperties(p)
    def _escape(self):
        if self.ui.mode=='help':self.close_help()
        elif self.ui.mode in ('playing','paused'):self.toggle_pause()
        elif self.ui.mode=='finished':self.show_lobby()
        elif self.ui.mode in ('lobby','host_lobby','join_lobby'):self.back_to_menu()
        elif self.ui.mode=='about':self.back_to_menu()

    def _color_bomb(self,player,from_ai=False):
        if self.network_mode=='client':
            if player==1:self._remote_bomb=True
            return
        if (self.network_mode=='host' or (self.ai is not None and not from_ai)) and player==2:return
        if not self.match or not self.world or self.ui.mode!='playing':return
        events=self.match.use_color_bomb(player)
        if events is None:return
        center=self.match.runners[player]
        # A visual-only character impact reaction, never authoritative movement.
        opponent=2 if player==1 else 1
        if opponent in self.runners:
            victim=self.match.runners[opponent]
            if (victim.x-center.x)**2+(victim.y-center.y)**2 <= 3.4**2:
                self.runners[opponent].play_reaction('hit')
        if player in self.runners:self.runners[player].play_cinematic('blast')
        if self.particles:self.particles.explosion(center.x,center.y,player)
        self.world.environment.cinematic.blast(center.x,center.y,player)
        if self.camrig:self.camrig.impact(.7)
        self._sound('color_bomb')
        for event in events:
            self.world.capture(event)
        self.ui.update_hud(self.match)

    def _throw_grenade(self,player,from_ai=False,*,from_peer=False):
        if self.network_mode=='client':
            # A guest uses the BLUE (Q) controls locally but is player 2 on
            # the authoritative host. Never simulate a grenade on the guest.
            if player==1 and not from_peer:self._remote_grenade=True
            return
        if from_peer:
            # The only permitted exception to the host's local player-2 lock
            # is an input packet processed by the host's network event loop.
            if self.network_mode!='host' or player!=2:return
        elif player==2 and (self.network_mode=='host' or
                            (self.ai is not None and not from_ai)):
            return
        if not self.match or not self.world or self.ui.mode!='playing':return
        result=self.match.throw_grenade(player)
        if result is not None:
            if self.grenade_visuals:self.grenade_visuals.update(self.match,0.)
            self._sound('grenade_throw')

    def _grenade_exploded(self,event,transmit=True):
        if self.particles:
            self.particles.grenade_detonation(event['x'],event['y'],event['owner'],event['radius'])
        if self.world:
            self.world.environment.cinematic.blast(event['x'],event['y'],event['owner'],scale=1.3)
        if self.camrig:self.camrig.impact(1.)
        self._sound('grenade_blast')
        for victim in event.get('damages',{}):
            if int(victim) in self.runners:self.runners[int(victim)].play_reaction('knockback')
        if (transmit and self.network_mode=='host' and self.net and self.net.connected):
            self.net.send({'type':'grenade_fx','owner':event['owner'],
                'x':event['x'],'y':event['y'],'radius':event['radius'],
                'damages':event.get('damages',{})})

    def activate_power_from_hud(self,player,ability):
        """Single mouse entry point for all player powers, including LAN guest."""
        all_powers=('color_bomb','grenade','spray','shield','speed','trap',
                    'chain','airstrike','missile','allies','tornado','orbital_laser','dome','reclaim_wave',
                    'color_virus','freeze_opponent','emp_storm','teleport_portal','meteor_shower','paint_drones','hologram_decoys','giant_robot')
        if ability not in all_powers or player not in (1,2):return
        if not self.match or not self.world or self.ui.mode!='playing':return
        if self.match.finished or self.match.paused:return
        if self.network_mode=='client':
            if player!=2 or len(self._remote_ability_queue)>=5:return
            if ability=='color_bomb':self._remote_bomb=True
            elif ability=='grenade':self._remote_grenade=True
            else:self._remote_ability_queue.append(ability)
            return
        if (self.network_mode=='host' or self.ai is not None) and player!=1:return
        if ability=='color_bomb':self._color_bomb(player)
        elif ability=='grenade':self._throw_grenade(player)
        else:self._activate_ability(player,ability)

    def _ability(self,player,ability):
        if self.network_mode=='client':
            if player==1:self._remote_ability_queue.append(ability)
            return
        if (self.network_mode=='host' or self.ai is not None) and player==2:return
        self._activate_ability(player,ability)

    def _activate_ability(self,player,ability):
        if not self.match or not self.world or self.ui.mode!='playing':return
        changes=self.match.use_ability(player,ability)
        if changes is None:return
        runner=self.match.runners[player]
        if player in self.runners:self.runners[player].play_cinematic('power')
        if self.particles:
            self.particles.power_show(runner.x,runner.y,player,ability)
        if ability in ('chain','trap','orbital_laser','reclaim_wave','freeze_opponent','emp_storm','teleport_portal','meteor_shower','paint_drones','hologram_decoys','giant_robot'):
            self.world.environment.cinematic.blast(runner.x,runner.y,player,scale=.75)
        self._sound('power_'+ability)
        for event in changes:
            self.world.capture(event)
        if self.network_mode=='host' and self.net and self.net.connected:
            self.net.send({'type':'ability_fx','player':player,'ability':ability,
                           'x':runner.x,'y':runner.y})
        self.ui.update_hud(self.match)

    def _setup_audio(self):
        for manager in self.sfxManagerList:
            manager.setVolume(float(self.game_settings.get('effects_volume',.55)))
        for k in ('start','finish','claim_blue','claim_orange','click','color_bomb',
                  'power_spray','power_shield','power_speed','power_trap','power_chain',
                  'power_airstrike','power_missile','power_allies',
                  'power_tornado','power_orbital_laser','power_dome','power_reclaim_wave',
                  'power_color_virus','power_freeze_opponent','power_emp_storm','power_teleport_portal',
                  'power_meteor_shower','power_paint_drones','power_hologram_decoys','power_giant_robot',
                  'grenade_throw','grenade_blast'):
            try:self.effects[k]=self.loader.loadSfx(Filename.fromOsSpecific(resource('assets','sounds',k+'.wav')))
            except Exception as e:print('Sound unavailable:',k,e)
        try:
            self.music=self.loader.loadSfx(Filename.fromOsSpecific(resource('assets','music','color_sky_loop.wav')))
            self.music.setVolume(float(self.game_settings.get('music_volume',.28)))
            self.music.setLoop(True)
            self.music.play()
        except Exception as e:print('Music unavailable:',e)

    def _toggle_music(self):
        # Useful during play as well as a quick check that sound owns its loop.
        self.music_muted=not self.music_muted
        if self.music:
            if self.music_muted:
                self.music.stop()
            elif not self._shutdown_done:
                self.music.play()

    def _sound(self,name):
        s=self.effects.get(name)
        if s:s.play()

    def _shutdown_resources(self):
        if getattr(self, '_shutdown_done', False):
            return
        self._shutdown_done=True
        # Audio is stopped first; never depend on GC or OS process shutdown.
        silence_app(self)
        try:
            self._stop_network()
        except Exception:
            pass
        try:
            self._dispose_match()
        except Exception:
            pass
        try:
            self.taskMgr.remove('color-territory-main-loop')
        except Exception:
            pass

    def userExit(self):
        self._shutdown_resources()
        return super().userExit()

    def destroy(self):
        if getattr(self, '_game_destroy_called', False):
            return
        self._game_destroy_called=True
        self._shutdown_resources()
        return super().destroy()

    def _dispose_match(self):
        if self.particles:self.particles.clear()
        if self.grenade_visuals:self.grenade_visuals.clear()
        if self.special_visuals:self.special_visuals.clear()
        self.grenade_visuals=None
        self.special_visuals=None
        for runner in getattr(self,'runners',{}).values():
            runner.release()
        if self.world:self.world.destroy()
        self.world=None
        self.ai=None
        self.particles=None
        self.runners.clear()
        self.camrig=None
        self.running=False
        self.accumulator=0.0

    def switch_language(self):
        # Change only presentation while in the main menu, not during a match.
        if self.ui.mode!='menu':return
        value='fa' if language()=='en' else 'en'
        try:
            remember_language(value)
        except OSError:
            self.ui.build_menu()
            self.ui.rtl_caption('ذخیره زبان ممکن نیست.',0,.73,.85,.047)
            return
        set_language(value)
        props=WindowProperties()
        props.setTitle(tr('Behzad Color Territory 0.17.11.2 | جنگ قلمرو رنگی بهزاد'))
        self.win.requestProperties(props)
        self.ui.build_menu()

    def show_lobby(self):
        self.ui.build_lobby()

    def lobby_quality(self):
        """Session-local graphics preset; does not overwrite user configuration."""
        current=self.game_settings.get('graphics_quality','balanced')
        self.game_settings['graphics_quality']='high' if current!='high' else 'balanced'
        self.ui.build_lobby()

    def _stop_network(self):
        self.lan_ready=RoomReady()
        if self.net:self.net.stop()
        self.net=None
        if self.discovery:self.discovery.stop()
        self.discovery=None
        self.network_mode='local'
        self.peer_connected=False
        self.remote_input=(0.,0.)
        self.net_status=''

    def local_network_ips(self):
        return local_ipv4_addresses()

    def host_lan(self):
        if 'lan' not in getattr(self,'available_modes',('lan',)):
            return
        self._stop_network()
        self.network_mode='host'
        self.net_status='در انتظار اتصال بازیکن دوم...'
        self.net=LanSession('host').start()
        self.ui.build_host_lobby()

    def join_lan_screen(self):
        if 'lan' not in getattr(self,'available_modes',('lan',)):
            return
        self._stop_network()
        self.network_mode='client'
        self.net_status='در حال جست‌وجوی میزبان در شبکه...'
        self.discovery=LanDiscovery().start()
        self.ui.build_join_lobby()

    def join_lan(self,address):
        address=str(address).strip()
        if not address or len(address)>255:
            self.net_status='آدرس IP میزبان را وارد کنید'
            self.ui.build_join_lobby();return
        if self.net:self.net.stop()
        self.net_status='در حال اتصال به میزبان: '+address
        self.net=LanSession('client',host=address).start()
        self.ui.build_join_lobby()

    def toggle_lan_ready(self):
        if self.network_mode=='host':
            self.lan_ready.set_host(not self.lan_ready.host)
            self._broadcast_lobby_ready()
            self.ui.build_host_lobby()
        elif self.network_mode=='client' and self.peer_connected and self.net and self.net.connected:
            self.lan_ready.set_guest(not self.lan_ready.guest)
            self.net.send({'type':'ready','value':self.lan_ready.guest})
            self.ui.build_join_lobby()

    def _broadcast_lobby_ready(self):
        if self.network_mode=='host' and self.net and self.net.connected:
            self.net.send(self.lan_ready.snapshot())

    def host_begin_match(self):
        if (self.network_mode!='host' or not self.peer_connected or not self.net
                or not self.net.connected or not self.lan_ready.can_start(self.peer_connected)):
            return
        selected=self.level_path if self.level_path else self.lobby.level_path
        base=read_level(selected)
        spec=replace(base,duration=self.lobby.duration,
                     match_rules=replace(base.match_rules,victory_mode=self.lobby.victory_mode))
        self.net.send({'type':'start','level':level_data(spec)})
        self._launch_match(spec)

    def _network_events(self):
        if not self.net:return
        for ev in self.net.poll():
            name=ev.get('type')
            if name=='listening':
                self.net_status='اتاق آماده است؛ منتظر مهمان هستیم'
            elif name=='peer_joined' and self.network_mode=='host':
                self.peer_connected=True
                self.peer_name=ev.get('name','Guest')
                self.lan_ready.reset_guest()
                self.net_status='بازیکن دوم متصل شد: '+self.peer_name
                self._broadcast_lobby_ready()
                if self.ui.mode=='host_lobby':self.ui.build_host_lobby()
            elif name=='connected' and self.network_mode=='client':
                self.peer_connected=True
                self.lan_ready=RoomReady()
                self.net_status='متصل شدید؛ وضعیت آماده‌بودن را مشخص کنید'
                if self.ui.mode=='join_lobby':self.ui.build_join_lobby()
            elif name=='ready' and self.network_mode=='host' and self.peer_connected:
                try:
                    self.lan_ready.set_guest(checked_ready(ev.get('value')))
                    self._broadcast_lobby_ready()
                    if self.ui.mode=='host_lobby':self.ui.build_host_lobby()
                except ValueError:
                    self.net_status='پیام آماده‌بودن مهمان نامعتبر بود'
            elif name=='lobby_ready_state' and self.network_mode=='client':
                try:
                    self.lan_ready.receive_snapshot(ev)
                    if self.ui.mode=='join_lobby':self.ui.build_join_lobby()
                except ValueError:
                    self.net_status='وضعیت لابی دریافت‌شده نامعتبر است'
            elif name=='start' and self.network_mode=='client':
                try:
                    if not isinstance(ev.get('level'),dict):raise ValueError('Invalid level object')
                    spec=ArenaSpec.from_dict(ev['level'])
                    self._launch_match(spec)
                    self.net_status='مسابقه LAN'
                except (ValueError,KeyError,TypeError,AttributeError,OverflowError,RecursionError) as exc:
                    self.net_status='نقشه دریافت‌شده نامعتبر است: '+str(exc)
                    self.ui.build_join_lobby()
            elif name=='input' and self.network_mode=='host':
                try:
                    # Validate the whole guest command before any action is
                    # performed: a malformed throw flag must not partially
                    # apply the other abilities in the same packet.
                    dx,dy,bomb=validated_input(ev)
                    power=validated_ability_input(ev)
                    grenade=validated_grenade_input(ev)
                    self.remote_input=(dx,dy)
                    if bomb:self._color_bomb_from_peer()
                    if power:self._activate_ability(2,power)
                    if grenade:self._throw_grenade(2,from_peer=True)
                except (ValueError,TypeError):pass
            elif name=='special_fx' and self.network_mode=='client' and self.match:
                x,y,owner,kind=ev.get('x'),ev.get('y'),ev.get('owner'),ev.get('kind')
                if (type(x) is int and type(y) is int and type(owner) is int and
                    kind in ('airstrike','missile','allies','tornado','orbital_laser','dome','reclaim_wave','color_virus','freeze_opponent','emp_storm','teleport_portal','meteor_shower','paint_drones','hologram_decoys','giant_robot') and owner in (1,2) and
                    0<=x<self.match.spec.width and 0<=y<self.match.spec.height and
                    (x,y) not in self.match.blocked):
                    self._special_impact_fx({'x':x,'y':y,'owner':owner,'kind':kind},False)
            elif name=='grenade_fx' and self.network_mode=='client' and self.match:
                try:
                    if (type(ev.get('owner')) is int and ev['owner'] in (1,2) and
                            all(type(ev.get(k)) in (int,float) for k in ('x','y','radius')) and
                            all(__import__('math').isfinite(ev[k]) for k in ('x','y','radius')) and
                            0<ev['radius']<=self.match.spec.grenade.radius_tiles*self.match.spec.tile_size+.1):
                        self._grenade_exploded(ev,transmit=False)
                except (ValueError,TypeError,KeyError):pass
            elif name=='ability_fx' and self.network_mode=='client' and self.match:
                if self.particles and ev.get('ability') in ('spray','shield','speed','trap','chain','tornado','orbital_laser','dome','reclaim_wave','color_virus','freeze_opponent','emp_storm','teleport_portal','meteor_shower','paint_drones','hologram_decoys','giant_robot') and ev.get('player') in (1,2):
                    self.particles.power_show(self.match.runners[ev['player']].x,
                                              self.match.runners[ev['player']].y,
                                              ev['player'],ev['ability'])
                    if ev['ability'] in ('chain','trap','orbital_laser','reclaim_wave','freeze_opponent','emp_storm','teleport_portal','meteor_shower','paint_drones','hologram_decoys','giant_robot'):
                        self.world.environment.cinematic.blast(
                            self.match.runners[ev['player']].x,
                            self.match.runners[ev['player']].y,ev['player'],scale=.75)
            elif name=='interaction_fx' and self.network_mode=='client' and self.match:
                if (ev.get('player') in (1,2) and type(ev.get('x')) is int
                    and type(ev.get('y')) is int and
                    self.match.interactive.get((ev['x'],ev['y']))==ev.get('kind')):
                    self._interactive_fx(ev,transmit=False)
            elif name=='snapshot' and self.network_mode=='client' and self.match:
                try:
                    paused=ev.get('paused',False)
                    if type(paused) is not bool:raise ValueError('Invalid pause flag')
                    old=[row[:] for row in self.match.owner]
                    targets=apply_snapshot(self.match,ev['state'],apply_players=False)
                    self.smoother.ingest(targets)
                    self.match.paused=paused
                    for y,row in enumerate(self.match.owner):
                        for x,owner in enumerate(row):
                            if owner!=old[y][x]:
                                self.world.capture(CaptureEvent(x,y,owner,old[y][x]))
                    if self.match.finished and self.ui.mode=='playing':
                        self._sound('finish');self.ui.show_end(self.match.winner)
                except (ValueError,TypeError,KeyError,IndexError):
                    self.net_status='داده وضعیت مسابقه معتبر نیست'
            elif name in ('peer_left','disconnected','error'):
                if self.net and self.net._stop.is_set():continue
                self.net_status='ارتباط LAN قطع شد: '+str(ev.get('message',''))
                self.peer_connected=False
                self.lan_ready.reset_guest()
                self.remote_input=(0.,0.)
                if self.running:self._dispose_match();self.match=None
                if self.network_mode=='host' and self.ui.mode!='host_lobby':self.ui.build_host_lobby()
                elif self.network_mode=='client' and self.ui.mode!='join_lobby':self.ui.build_join_lobby()
        if self.ui.mode in ('host_lobby','join_lobby'):
            self.ui.update_network_status(self.net_status)

    def _color_bomb_from_peer(self):
        if self.network_mode!='host' or not self.match or self.ui.mode!='playing':return
        events=self.match.use_color_bomb(2)
        if events is None:return
        center=self.match.runners[2]
        if self.particles:self.particles.explosion(center.x,center.y,2)
        self.world.environment.cinematic.blast(center.x,center.y,2)
        self._sound('color_bomb')
        for event in events:self.world.capture(event)

    def discovered_hosts(self):
        return self.discovery.hosts() if self.discovery else {}

    def refresh_lan_hosts(self):
        self.ui.build_join_lobby()

    def lobby_next_map(self,step):
        self.lobby.cycle(step)
        self.ui.build_lobby()

    def lobby_match_mode(self, mode):
        if mode not in getattr(self,'available_modes',('local_two_players','solo_ai','lan')):
            return
        self.lobby.set_mode(mode)
        self.ui.build_lobby()

    def lobby_ai_difficulty(self,step):
        self.lobby.cycle_ai_difficulty(step)
        self.ui.build_lobby()

    def lobby_victory(self,step=1):
        self.lobby.cycle_victory(step)
        self.ui.build_lobby()

    def lobby_duration(self,step):
        self.lobby.adjust_duration(step)
        self.ui.build_lobby()

    def begin_match(self):
        self._stop_network()
        chosen=self.level_path if self.level_path else self.lobby.level_path
        spec=read_level(chosen)
        if self.level_path is None:
            spec=replace(spec,duration=self.lobby.duration,
                         match_rules=replace(spec.match_rules,victory_mode=self.lobby.victory_mode))
        self._launch_match(spec)

    def _launch_match(self,spec):
        self._dispose_match()
        self.match=Match(spec)
        self.ai=(TerritoryBot(self.lobby.ai_difficulty,player=2,settings=spec.ai_settings)
                 if self.network_mode=='local' and self.lobby.mode=='solo_ai' else None)
        self.world=ArenaVisual(self,self.match)
        self.runners={i:Robot(self.world,i,self.match.runners[i]) for i in (1,2)}
        self.particles=PaintFX(self.world) if self.match.spec.particles_enabled else None
        self.grenade_visuals=GrenadeVisuals(self.world) if self.match.spec.grenade.enabled else None
        self.special_visuals=SpecialPowerVisuals(self.world,self.particles)
        self.camrig=CameraRig(self,self.match)
        self.ui.build_hud()
        self.running=True
        self.keys.clear()
        self.smoother=SmoothPlayers()
        self._last_client_input=None
        self._remote_ability=None
        self._remote_ability_queue=[]
        self._remote_grenade=False
        self._sound('start')
        self.ui.update_hud(self.match)

    def back_to_menu(self):
        self._stop_network()
        self._dispose_match()
        self.match=None
        self.ui.build_menu()
        self.keys.clear()

    def show_about(self):
        self.ui.show_about()

    def show_help(self):
        if self.ui.mode=='help':return
        self.help_origin=self.ui.mode
        self.ui.show_help()

    def close_help(self):
        if self.help_origin=='playing':self.ui.build_hud()
        elif self.help_origin=='paused':self.ui.build_hud();self.ui.show_pause()
        else:self.ui.build_menu()

    def toggle_pause(self):
        if self.network_mode=='client':return
        if not self.match or self.match.finished:return
        if self.ui.mode=='help':return
        if self.ui.mode=='paused':
            self.match.paused=False
            self.ui.build_hud()
            self.keys.clear()
        elif self.ui.mode=='playing':
            self.match.paused=True
            self.ui.show_pause()
            self.keys.clear()

    def _on_window_event(self,win):
        if win is None or not win.getProperties().getOpen():
            self._shutdown_resources()
            return
        if getattr(self,'ui',None):
            self.ui.resize()

    def _commands(self,ai_move=None):
        def v(a,b):return (int(a in self.keys)-int(b in self.keys))
        return {1:(v('d','a'),v('w','s')),
                2:(ai_move if self.ai is not None and ai_move is not None else
                   self.remote_input if self.network_mode=='host' else
                   (v('arrow_right','arrow_left'),v('arrow_up','arrow_down')))}

    def _special_impact_fx(self,event,transmit=True):
        x,y=self.match.cell_center(event['x'],event['y'])
        if self.particles:
            self.particles.special_impact(x,y,event['owner'],event['kind'])
        if self.world:self.world.environment.cinematic.blast(x,y,event['owner'],scale=1.2)
        if self.camrig and event['kind'] in ('missile','orbital_laser','tornado','emp_storm','freeze_opponent','meteor_shower','giant_robot'):
            self.camrig.impact(.9 if event['kind']=='missile' else .8 if event['kind']=='freeze_opponent' else 1.12 if event['kind']=='giant_robot' else 1.05)
        if transmit and self.network_mode=='host' and self.net and self.net.connected:
            self.net.send({'type':'special_fx',**event})

    def _interactive_fx(self, interaction, *, transmit=True):
        """One visible pulse per authorized pad trigger, also broadcast to LAN guest."""
        col,row,player=interaction['x'],interaction['y'],interaction['player']
        if self.world:
            self.world.trigger_interaction(col,row,player)
            x,y=self.match.cell_center(col,row)
            if self.particles:
                self.particles.burst(x,y,player)
        if transmit and self.network_mode=='host' and self.net and self.net.connected:
            self.net.send({'type':'interaction_fx','x':col,'y':row,'player':player,
                           'kind':interaction['kind']})

    def _profiled_tick(self,task):
        started=perf_counter()
        try:
            return self._tick(task)
        finally:
            self.cpu_profile.add(perf_counter()-started)

    def _tick(self,task):
        real_dt=max(0.,ClockObject.getGlobalClock().getDt())
        self.frame_timing.sample(real_dt)
        dt=min(real_dt,.065)
        self._network_events()
        if self.ui.mode=='join_lobby' and self.discovery and not self.peer_connected:
            choices=self.discovered_hosts()
            if choices:self.ui.update_network_status('میزبان پیدا شد: '+', '.join(choices))
        if not self.match or not self.running:return Task.cont
        if self.ui.mode not in ('playing','paused'):
            return Task.cont
        if self.network_mode=='client':
            self._net_tx_accumulator+=dt
            if self.net and self.net.connected and self._net_tx_accumulator>=.05:
                self._net_tx_accumulator=0.
                dx=int('d' in self.keys)-int('a' in self.keys)
                dy=int('w' in self.keys)-int('s' in self.keys)
                self.net.send(input_message(dx,dy,self._remote_bomb,
                                            self._remote_ability_queue[0] if self._remote_ability_queue else None,
                                            grenade=self._remote_grenade))
                if self._remote_ability_queue:self._remote_ability_queue.pop(0)
                self._remote_bomb=False
                self._remote_grenade=False
                self._remote_ability=None
            self.smoother.update(self.match,dt)
        elif not self.match.paused and not self.match.finished:
            self.accumulator+=dt
            count=0
            while self.accumulator>=FIXED_STEP and count<5:
                ai_move=None
                if self.ai:
                    ai_move,action=self.ai.step(self.match,FIXED_STEP)
                    if action=='bomb':self._color_bomb(2,from_ai=True)
                    elif action=='grenade':self._throw_grenade(2,from_ai=True)
                    elif action:self._activate_ability(2,action)
                events=self.match.tick(FIXED_STEP,self._commands(ai_move))
                for grenade in self.match.grenade_events:
                    if grenade['type']=='explode':self._grenade_exploded(grenade)
                for impact in self.match.special_impacts:
                    self._special_impact_fx(impact)
                for interaction in self.match.interaction_events:
                    self._interactive_fx(interaction)
                for event in events:
                    x,y=self.match.cell_center(event.x,event.y)
                    self.world.capture(event)
                    if event.owner in (1,2):
                        if self.particles:self.particles.burst(x,y,event.owner)
                        self._sound('claim_blue' if event.owner==1 else 'claim_orange')
                for hazard in self.match.hazard_events:
                    if hazard['type']=='impact':
                        x,y=self.match.cell_center(hazard['x'],hazard['y'])
                        if self.particles:self.particles.hazard_impact(x,y)
                        if self.world:self.world.environment.cinematic.blast(x,y,1,scale=.65)
                self.accumulator-=FIXED_STEP
                count+=1
            if count>=5:self.accumulator=min(self.accumulator,FIXED_STEP)
        if self.network_mode=='host' and self.net and self.net.connected:
            self._net_tx_accumulator+=dt
            if self._net_tx_accumulator>=1/16:
                self._net_tx_accumulator=0.
                self.net.send({'type':'snapshot','state':self.match.snapshot(),
                               'paused':self.match.paused})
        self.world.update(dt)
        if self.grenade_visuals:self.grenade_visuals.update(self.match,dt)
        if self.special_visuals:self.special_visuals.update(self.match,dt)
        if not self.match.paused and not self.match.finished:
            for number,runner in self.match.runners.items():
                if runner.moving and self.particles:self.particles.trail(number,runner.x,runner.y,dt)
        if self.particles:self.particles.update(dt)
        now=self.match.elapsed
        for runner in self.runners.values():runner.update(dt,now)
        self.camrig.update(dt)
        self.ui.update_hud(self.match)
        if self.match.finished and self.ui.mode=='playing':
            if self.particles and self.match.winner in (1,2):self.particles.celebrate(self.match.winner)
            self._sound('finish')
            self.ui.show_end(self.match.winner)
        return Task.cont

    def _toggle_fps(self):
        self.setFrameRateMeter(not getattr(self,'_fps',False))
        self._fps=not getattr(self,'_fps',False)

    def _toggle_frame_recording(self):
        if self.frame_timing.recording:
            self.frame_timing.stop()
            self.cpu_profile.stop()
            print('[FPS] Recording stopped:',self.frame_timing.summary())
        else:
            self.frame_timing.start()
            if self.game_settings.get('optimization',{}).get('profile_cpu',True):
                self.cpu_profile.start()
            print('[FPS] Recording started. F10 saves a JSON summary.')

    def _save_frame_report(self):
        self.frame_timing.stop()
        self.cpu_profile.stop()
        try:
            window=self.win.getProperties()
            resolution=(int(window.getXSize()),int(window.getYSize()))
            output=Path.home()/'BehzadColorTerritory'/'diagnostics'/('fps_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'.json')
            result=self.frame_timing.save(
                output,quality=self.game_settings.get('graphics_quality','balanced'),
                level_name=(self.match.spec.title if self.match else self.lobby.level_name),
                resolution=resolution,
                diagnostics=runtime_diagnostics(self,self.cpu_profile))
            print('[FPS] Report saved to',result)
        except Exception as exc:
            print('[FPS] Could not save performance report:',exc)
