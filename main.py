"""Game entry point, including the staged EXE graphics smoke test."""
from __future__ import annotations
from game.ui.language import initialize_language, set_language

import argparse
import sys
import traceback
from pathlib import Path



def _advance_smoke_actor(robot, duration: float = .46) -> None:
    """Advance the frozen-EXE GLB reaction probe at valid frame intervals.

    Production character controllers deliberately reject frame deltas above
    0.25 seconds.  The smoke test needs to inspect a reaction after 0.46
    seconds of animation; that is elapsed time, NOT one frame's delta.
    """
    import math
    if not math.isfinite(duration) or not 0.0 <= duration <= 2.0:
        raise ValueError('Invalid smoke animation duration')
    if duration == 0.0:
        return
    frames = max(1, math.ceil(duration * 60.0))
    frame_dt = duration / frames
    for frame in range(1, frames + 1):
        robot.update(frame_dt, frame * frame_dt)


def smoke_test(app, scene_path=None):
    """Exercise actual Panda3D UI textures and 3D scene in a built executable."""
    if app.ui.mode != 'splash':
        raise AssertionError('Initial splash UI is missing')
    app.ui.build_menu()
    if app.ui.mode != 'menu':
        raise AssertionError('Main menu did not load')
    app.show_lobby()
    if app.ui.mode!='lobby' or not app.lobby.maps:
        raise AssertionError('Real local two-player map lobby did not load')
    # 0.8: the same executable must present a playable single-player choice.
    app.lobby.set_mode('solo_ai')
    app.lobby.cycle_ai_difficulty(1)
    app.ui.build_lobby()
    if app.lobby.ai_difficulty not in ('easy','normal','hard'):
        raise AssertionError('AI difficulty selector did not respond')
    selected=app.lobby.level_path
    app.lobby_next_map(1)
    app.lobby_next_map(-1)
    if app.lobby.level_path!=selected:
        raise AssertionError('Lobby map selection is unstable')
    # 0.11: the frozen EXE must include the LAN-ready gate and diagnostics.
    from game.network.ready import RoomReady
    test_gate=RoomReady()
    test_gate.set_host(True)
    if test_gate.can_start(True):
        raise AssertionError('Host can start without guest readiness')
    test_gate.set_guest(True)
    if not test_gate.can_start(True) or test_gate.can_start(False):
        raise AssertionError('LAN ready gate is broken')
    from game.core.benchmark import FrameTiming
    frame_probe=FrameTiming()
    frame_probe.start()
    for _ in range(120):frame_probe.sample(1/60)
    if frame_probe.summary()['avg_fps']!=60.0:
        raise AssertionError('FPS sampling is inconsistent')
    # Exercise every LAN lobby widget without opening sockets in the EXE test.
    app.ui.build_host_lobby()
    if app.ui.mode!='host_lobby':raise AssertionError('LAN host lobby not rendered')
    app.ui.build_join_lobby()
    if app.ui.mode!='join_lobby':raise AssertionError('LAN join/IP field not rendered')
    app.back_to_menu()
    app.show_help()
    if app.ui.mode != 'help':
        raise AssertionError('Help overlay did not load')
    app.close_help()
    app.show_about()
    if app.ui.mode != 'about':
        raise AssertionError('About overlay did not load')
    app.back_to_menu()
    app.begin_match()
    if app.ai is None:
        raise AssertionError('Solo lobby did not create an actual computer opponent')
    start_ai=app.match.score[2]
    for _ in range(180):
        command,action=app.ai.step(app.match,1/60)
        if action=='bomb':app.match.use_color_bomb(2)
        elif action=='grenade':app.match.throw_grenade(2)
        elif action:app.match.use_ability(2,action)
        app.match.tick(1/60,{2:command})
    if app.match.score[2]<=start_ai:
        raise AssertionError('AI did not capture any additional tiles')
    if app.match.spec.interactive_cells:
        if len(app.world._interactive_nodes)!=len(app.match.spec.interactive_cells):
            raise AssertionError('Interactive 3D devices are missing')
        x,y,kind=app.match.spec.interactive_cells[0]
        app.match.pad_cooldown[(x,y)]=0.
        app.match._trigger_interactive((x,y),2)
        if not app.match.interaction_events:
            raise AssertionError('Interactive device does not affect game state')
        app._interactive_fx(app.match.interaction_events[-1])
    if len(app.runners)!=2 or any(not hasattr(robot,'helmet') for robot in app.runners.values()):
        raise AssertionError('0.11 articulated robot helmet or runners missing')
    if any(getattr(robot,'contact_shadow',None) is None for robot in app.runners.values()):
        raise AssertionError('0.12 feathered contact shadows did not load')
    if getattr(app.world,'shadow_map_size',None) != (2048 if app.game_settings.get('graphics_quality')=='high' else 0):
        raise AssertionError('0.12 shadow tier did not configure correct map budget')
    # 0.14: a successful EXE MUST load both supplied GLB files as skeletal
    # Actors with their embedded animation tracks; no silent proxy robots.
    from game.player.rigged_assets import load_manifest
    from game.core.resources import resource
    expected_rigs=load_manifest(Path(resource('assets','models','robots')))
    for number in (1,2):
        filename=expected_rigs[number].model.name
        robot=app.runners[number]
        if robot.skinned_actor is None or robot.rig_spec.model.name!=filename:
            raise AssertionError('Supplied skeletal GLB character was not loaded: '+filename)
        if not robot.rig_spec.embedded:
            raise AssertionError('Skinned Actor incorrectly loaded as external clips')
        available={str(a) for a in robot.skinned_actor.getAnimNames()}
        if not set(robot.rig_spec.clips.values()).issubset(available):
            raise AssertionError('Embedded character animation tracks missing: '+filename)
        if not robot.play_reaction('hit'):
            raise AssertionError('Hit animation did not play: '+filename)
        _advance_smoke_actor(robot, .46)
        if robot.skeletal_animation is None:
            raise AssertionError('GLB animation blender missing')
        robot.update(.01,.47)
        # Both underlying authored clips must be mixed without replacing the
        # Actor or touching the authoritative match/network state.
        old_moving=robot.source.moving
        try:
            robot.source.moving=True
            robot.update(.16,.63)
            if robot.skeletal_animation.walk_weight<=0:
                raise AssertionError('GLB Walk clip never blended in')
            if not (0<=robot.skeletal_animation.last_pose.reaction_weight<=1):
                raise AssertionError('GLB reaction weight invalid')
        finally:
            robot.source.moving=old_moving
    if app.pbr_pipeline is None:
        raise AssertionError('GLB character PBR pipeline did not initialize (Balanced AND High require it)')
    from game.player.orientation import glb_visual_heading
    for runner in app.runners.values():
        if runner.skinned_mount is None or not math.isfinite(runner.rig_spec.forward_offset):
            raise AssertionError('Supplied GLB visual forward offset not calibrated')
        if abs((runner.skinned_mount.getH() - glb_visual_heading(runner.last_heading,
                  runner.rig_spec.forward_offset) + 180) % 360 - 180) > 0.01:
            raise AssertionError('Supplied GLB Actor mount is facing the wrong heading')
    if not all(hasattr(robot,'motion_accents') for robot in app.runners.values()):
        raise AssertionError('0.13 character turn/landing animation layer missing')
    if not hasattr(app.world,'shadow_active'):
        raise AssertionError('Graphics quality fallback state is missing')
    if not app.world or len(app.world._tiles) != app.match.playable_tiles:
        raise AssertionError('3D board geometry does not match match rules')
    if app.ui.mode != 'playing':
        raise AssertionError('Score/timer UI did not load')
    if app.match.spec.water_enabled:
        if not getattr(app.world.environment.water,'meshes',None):
            raise AssertionError('Water mesh not present in active level')
        app.world.environment.water.update(.08)
        from game.territory.water_settings import WaterSettings
        if not isinstance(app.world.environment.water.settings,WaterSettings):
            raise AssertionError('Per-map water settings were not loaded')
        if len(app.world.environment.water.meshes)!=4:
            raise AssertionError('Surrounding ocean has missing sections')
    if app.match.spec.particles_enabled:
        if app.particles is None:
            raise AssertionError('Particle emitter missing from scene')
        start=app.match.runners[1]
        app.particles.burst(start.x,start.y,1)
        app.particles.explosion(start.x,start.y,1)
        app.particles.update(.016)
        if (app.match.spec.particle_profiles.get('claim').density>0 or
                app.match.spec.particle_profiles.get('blast').density>0) and not app.particles.particles:
            raise AssertionError('Explosion did not produce visible particles')
    # 0.15.9: verify a physical, visible timed grenade in the frozen scene,
    # then wait the full fuse and require real impact/paint state.
    if app.match.spec.grenade.enabled and not app.match.finished:
        placed=app.match.throw_grenade(1)
        if placed is None or not app.grenade_visuals:
            raise AssertionError('Timed grenade could not be placed')
        app.grenade_visuals.update(app.match,.016)
        if placed['id'] not in app.grenade_visuals.nodes:
            raise AssertionError('Timed grenade is not a 3D rendered object')
        detonated=False
        for _ in range(int(app.match.spec.grenade.fuse*10)+1):
            app.match.tick(.1,{})
            detonated |= any(e['type']=='explode' for e in app.match.grenade_events)
        if not detonated or app.match.grenades:
            raise AssertionError('Grenade did not detonate at end of fuse')
        if app.particles:
            app.particles.grenade_detonation(placed['x'],placed['y'],1)
            app.particles.update(.016)
    cinematic=app.world.environment.cinematic
    emitted=cinematic.blast(0,0,1)
    cinematic.update(.04)
    if (app.match.spec.scene_settings.fire_enabled and
            any(app.match.spec.particle_profiles.get(slot).density>0
                for slot in ('flame','smoke','spark')) and emitted==0):
        raise AssertionError('Cinematic fire emitter did not create material particles')
    from dataclasses import replace
    previous=cinematic.settings
    cinematic.settings=replace(previous,rain_enabled=True,rain_intensity=1.)
    cinematic.update(.09)
    if app.match.spec.particle_profiles.get('rain').density>0 and not cinematic.rain:
        raise AssertionError('Randomized rain did not emit 3D drops')
    cinematic.settings=previous
    if app.match.spec.color_bomb_enabled:
        result=app.match.use_color_bomb(1)
        if result is None or app.match.bomb_cooldown[1]<=0:
            raise AssertionError('Color bomb power did not work')
    # 0.6: verify every authored ability against the actual Panda3D scene.
    from game.core.powers import ABILITIES
    if app.match.spec.powers.double_score and app.match.spec.bonus_cells:
        if not app.match.bonus_cells:
            raise AssertionError('Double-score cells were not loaded into the live board')
    for ability in ABILITIES:
        if getattr(app.match.spec.powers,ability):
            app._activate_ability(1,ability)
            if app.match.power_cooldown[1][ability]<=0:
                raise AssertionError('Special ability not running: '+ability)
    # 0.9: Survival hazards must exist and render in the frozen executable.
    if app.match.spec.match_rules.victory_mode=='survival':
        for _ in range(int(app.match.spec.match_rules.survival_wave_period*10)+2):
            app.match.tick(.1)
        if not app.match.hazards or app.match.wave_number<1:
            raise AssertionError('Survival mode has no timed warning zones')
        app.world.update(.04)
        if not getattr(app.world,'_hazard_markers',None):
            raise AssertionError('No visible 3D hazard warning markers')
        first=app.match.hazards[0]
        if app.particles:
            x,y=app.match.cell_center(first['x'],first['y'])
            app.particles.hazard_impact(x,y)
    app.world.update(.04)
    if app.match.spec.powers.trap and not app.world._trap_markers:
        raise AssertionError('3D trap markers did not appear in the arena')
    # Regression: the original version reused a GeomNode directly under the
    # same parent for every tile.  Only one tile was drawn while the Python
    # dictionary misleadingly contained all 134 entries.
    unique_tiles = {node.getKey() for node in app.world._tiles.values()}
    if len(unique_tiles) != app.match.playable_tiles:
        raise AssertionError('Arena tile transforms are not independent; only a few tiles will render')
    visible_geometry = app.world.root.findAllMatches('**/+GeomNode').getNumPaths()
    if visible_geometry < app.match.playable_tiles:
        raise AssertionError('Arena geometry is missing from the Panda3D scene graph')
    # Regression: the robot face is authored along local -Y, not +Y.
    # Checking a rendered robot's actual Panda3D quaternion prevents the
    # "runs backward" defect from surviving a successful EXE build.
    import math
    from panda3d.core import Vec3
    for robot in app.runners.values():
        original_heading = robot.source.heading
        original_visual = robot.last_heading
        original_moving = robot.source.moving
        try:
            for dx, dy in ((0, 1), (1, 0), (0, -1), (-1, 0), (1, 1)):
                length = math.hypot(dx, dy)
                robot.source.heading = math.degrees(math.atan2(-dx, dy))
                robot.last_heading = robot.source.heading
                robot.update(0, 0)
                forward = robot.pose.getQuat(app.world.root).xform(Vec3(0, -1, 0))
                aligned = (forward.x * dx + forward.y * dy) / length
                if aligned < 0.995:
                    raise AssertionError(
                        f'Robot {robot.number} faces backward: {dx=}, {dy=}, {aligned=:.3f}'
                    )
                if robot.skinned_mount is not None:
                    # GLB assets are authored facing -Y: verify ACTOR mount
                    # under the very same heading as the old validated robot.
                    from game.player.orientation import glb_visual_heading
                    mesh_h = robot.skinned_mount.getH()
                    expected_h = glb_visual_heading(robot.last_heading, robot.rig_spec.forward_offset)
                    error = ((mesh_h - expected_h + 180) % 360) - 180
                    if abs(error) > .1:
                        raise AssertionError(f'GLB {robot.number} wrong visual mount: {mesh_h=}, {expected_h=}')
                    glb_forward = robot.skinned_mount.getQuat(app.world.root).xform(Vec3(0,-1,0))
                    # The 0.15.6 visual-only lean/bank tilts the mounted
                    # Actor slightly. Judge facing in the horizontal plane,
                    # not by including decorative vertical tilt.
                    horizontal = math.hypot(glb_forward.x, glb_forward.y)
                    glb_aligned = ((glb_forward.x * dx + glb_forward.y * dy)
                                   / max(1e-8, length * horizontal))
                    if glb_aligned < 0.995:
                        raise AssertionError(f'GLB {robot.number} facing away from movement: {dx=}, {dy=}, {glb_aligned=:.3f}')
        finally:
            robot.source.heading = original_heading
            robot.source.moving = original_moving
            robot.last_heading = original_visual
            robot.update(0, 0)
    for _ in range(12):
        app.taskMgr.step()
    if scene_path is not None:
        from game.core.visual_check import capture_and_check_arena
        capture_and_check_arena(app, scene_path)
    if not all(app.effects.get(key) for key in ('start','finish','claim_blue','claim_orange','click','color_bomb',
                 'power_spray','power_shield','power_speed','power_trap','power_chain',
                 'grenade_throw','grenade_blast')) or not app.music:
        raise AssertionError('One or more audio files failed to load in the staged EXE')
    app.toggle_pause()
    if app.ui.mode != 'paused':
        raise AssertionError('Pause UI did not load')
    app.toggle_pause()
    app.ui.show_end(1)
    if app.ui.mode != 'finished':
        raise AssertionError('Game-over UI did not load')
    app.back_to_menu()
    if app.ui.mode != 'menu':
        raise AssertionError('Return to menu failed')


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--editor-smoke',action='store_true',help='Test the editor UI without starting the event loop')
    parser.add_argument('--editor-smoke-report',type=Path,default=None,
                        help='Write editor smoke result to a file (safe for windowed EXE)')
    parser.add_argument('--game', action='store_true',help='Launch the sample game')
    parser.add_argument('--character-preview',action='store_true',help='Open the real GLB Actor viewer')
    parser.add_argument('--character-team',type=int,choices=(1,2),default=None)
    parser.add_argument('--character-model',type=Path,default=None)
    parser.add_argument('--character-clip',choices=('idle','run','hit','knockback','sprint','victory','defeat'),default='idle')
    parser.add_argument('--scene3d',action='store_true',help='Direct 3D map editor for Color Territory')
    parser.add_argument('--scene3d-smoke',action='store_true',help='Validate 3D editing inside a staged EXE')
    parser.add_argument('--scene3d-report',type=Path,default=None)
    parser.add_argument('--level',type=Path,default=None,help='Level JSON (created by the editor)')
    parser.add_argument('--graphics-quality',choices=('balanced','high'),default=None,
                        help='Temporary graphics tier for testing the staged EXE')
    parser.add_argument('--preview',action='store_true',help='3D level preview without running the timer')
    parser.add_argument('--smoke-test', action='store_true',
                        help='Open game, verify UI/3D assets, then exit (release validation)')
    parser.add_argument('--smoke-report', type=Path, default=None)
    parser.add_argument('--smoke-metrics', type=Path, default=None,
                        help='Write REAL staged GPU-window frame timings during smoke test')
    parser.add_argument('--language', choices=('fa','en'), default=None, help='Display language (CLI, environment, stored preference, then Persian)')
    args = parser.parse_args(argv)
    # Explicit language or normal language launcher updates the preference,
    # but smoke tests, previews and child tools must not write user settings.
    remember=(not (args.editor_smoke or args.smoke_test or args.preview or args.scene3d
                   or args.scene3d_smoke or args.character_preview)
              and (args.language is not None or __import__('os').environ.get('BCT_REMEMBER_LANGUAGE')=='1'))
    try:
        initialize_language(args.language,remember=remember)
    except OSError:
        # A non-writable preference directory must not prevent launching.
        initialize_language(args.language)
    if args.editor_smoke:
        # PyInstaller's --windowed executable has no attached console and may
        # not contain retrievable .py source files. Never use inspect.getsource
        # or require stdout inside a frozen application's startup checks.
        root = None
        try:
            from editor.studio import Studio
            import tkinter as tk
            from editor.persian_text import display_text
            root = tk.Tk()
            root.withdraw()
            studio = Studio(root)
            root.update_idletasks()
            if not studio.canvas or not studio.fields or not studio.project_list:
                raise AssertionError('Editor UI did not initialize')
            if display_text('ابزارهای طراحی') == 'ابزارهای طراحی':
                raise AssertionError('RTL static labels are not shaped for Windows')
            if 'F5' not in display_text('اجرای بازی F5'):
                raise AssertionError('LTR controls inside RTL labels are inverted')
            # Exercise the real Pillow/Tk image path instead of examining its
            # Python implementation, which is unavailable in frozen binaries.
            probe = studio._rtl_icon('آزمایش نمایش فارسی', '#192640', '#eaf4ff', size=16)
            if probe.width() < 20 or probe.height() < 12:
                raise AssertionError('RTL image did not render at a usable size')
            markers = 'RTL_BASIC_PASS\nRTL_RENDER_PASS\nEDITOR_SMOKE_PASS\n'
            if args.editor_smoke_report:
                args.editor_smoke_report.parent.mkdir(parents=True, exist_ok=True)
                args.editor_smoke_report.write_text(markers, encoding='ascii')
            if sys.stdout is not None:
                print(markers, end='', flush=True)
            return 0
        except Exception:
            error = traceback.format_exc()
            logdir = Path.home() / 'BehzadColorStudio'
            logdir.mkdir(parents=True, exist_ok=True)
            (logdir / 'editor_error.log').write_text(error, encoding='utf-8')
            if args.editor_smoke_report:
                args.editor_smoke_report.parent.mkdir(parents=True, exist_ok=True)
                args.editor_smoke_report.write_text('EDITOR_SMOKE_FAIL\n' + error,
                                                    encoding='utf-8')
            if sys.stderr is not None:
                print(error, file=sys.stderr)
            return 1
        finally:
            if root is not None:
                root.destroy()
    if args.scene3d_smoke:
        import tempfile, shutil
        from game.core.resources import resource
        from editor.scene3d import SceneEditor3D
        from editor.model import LevelDocument
        # Use a temporary, writable map to protect user projects and bundled demos.
        with tempfile.TemporaryDirectory(prefix='bct_scene3d_') as temp:
            level=Path(temp)/'staged_scene.json'
            shutil.copyfile(Path(resource('levels','studio_demo.json')),level)
            editor=None
            try:
                editor=SceneEditor3D(level)
                # Validate the actual Persian 3D tool palette (not source introspection).
                from game.ui.rtl_widgets import compact_label_image
                from editor.scene3d import LABELS
                if len(editor.buttons)!=len(LABELS) or 'مانع' not in LABELS:
                    raise AssertionError('Persian 3D authoring palette missing')
                image=compact_label_image('ابزارهای طراحی سه‌بعدی')
                if image.width<30 or image.height<12:
                    raise AssertionError('Persian 3D font raster unavailable')
                editor.select('bonus')
                free_cell=next((x,y) for y in range(editor.match.spec.height)
                    for x in range(editor.match.spec.width)
                    if (x,y) not in editor.match.blocked
                       and (x,y) not in editor.match.spec.spawns
                       and (x,y) not in editor.match.bonus_cells)
                if not editor.paint_cell(*free_cell):
                    raise AssertionError('3D editor cannot paint and save a tile')
                editor._flush_rebuild()  # Deferred rebuild, required before inspecting 3D scene
                if free_cell not in LevelDocument.load(level).data['bonus_cells']:
                    # JSON stores arrays instead of tuple cells.
                    if list(free_cell) not in LevelDocument.load(level).data['bonus_cells']:
                        raise AssertionError('3D editor did not persist its edit')
                editor.undo()
                if list(free_cell) in LevelDocument.load(level).data['bonus_cells']:
                    raise AssertionError('3D editor undo did not persist')
                # Version 0.8 devices must survive painting, save and 3D rebuild.
                for kind in ('speed_pad','paint_fountain'):
                    editor.select(kind)
                    if not editor.paint_cell(*free_cell):
                        raise AssertionError('3D editor cannot place '+kind)
                    editor._flush_rebuild()
                    if editor.match.interactive.get(free_cell)!=kind:
                        raise AssertionError('3D device not represented by scene/game rules')
                    if free_cell not in editor.world._interactive_nodes:
                        raise AssertionError('3D device mesh is absent: '+kind)
                    editor.undo()
                    if free_cell in editor.match.interactive:
                        raise AssertionError('3D undo did not remove '+kind)
                # 0.16: direct scene editor and renderer must agree on the
                # actual 3D transform, editable selection hierarchy and layers.
                obj=editor.doc.data['objects'][0]
                cell=(obj['x'],obj['y'])
                editor.choose_object(cell)
                editor.set_mode('move')
                if not getattr(editor,'_panel_controls',None) or editor.gizmo.isHidden():
                    raise AssertionError('3D object hierarchy or move gizmo is unavailable')
                editor.doc.set_decoration(*cell,offset=(.2,-.15,.35),yaw=65,scale=1.5)
                editor.doc.save(level)
                editor._flush_rebuild(force=True)
                node=editor.world.editor_object_nodes.get(cell)
                if node is None or abs(node.getH()-65)>.01 or abs(node.getScale().x-1.5)>.01:
                    raise AssertionError('Saved 3D object transform is not rendered')
                editor.choose_object(cell)
                editor.add_layer()
                editor.assign_selected_layer()
                layer=editor.active_layer
                editor.toggle_layer('visible')
                if not editor.world.editor_object_nodes[cell].isHidden():
                    raise AssertionError('Hidden editor layer still displays its decorations')
                editor.toggle_layer('visible')
                if editor.world.editor_object_nodes[cell].isHidden():
                    raise AssertionError('Restored editor layer remains hidden')
                from game.network.protocol import level_data
                from game.core.state import ArenaSpec
                carried=ArenaSpec.from_dict(level_data(ArenaSpec.from_dict(editor.doc.data)))
                if carried.object_visuals[0].layer!=layer:
                    raise AssertionError('Transform metadata was lost in LAN map transfer')
                # 0.16.1: verify a *real* 3D terrain mesh, editable exterior,
                # save/reload, and authoritative map transport in the EXE.
                before_tiles=len(editor.world._tiles)
                editor.set_mode('terrain')
                editor.select_terrain_tool('raise')
                if not editor.terrain_cell_paint(-2,-2):
                    raise AssertionError('3D terrain height brush was not applied')
                editor._flush_rebuild()
                if editor.world.terrain_mesh is None or not editor.world.terrain_mesh.findAllMatches('**/+GeomNode').getNumPaths():
                    raise AssertionError('No exterior heightfield geometry was drawn')
                if len(editor.world._tiles)!=before_tiles:
                    raise AssertionError('Terrain altered the playable arena grid')
                editor.select_terrain_tool('road')
                editor.terrain_cell_paint(-3,-2)
                editor._flush_rebuild()
                from game.territory.terrain import TerrainSettings
                scene=TerrainSettings.from_dict(LevelDocument.load(level).data['terrain'],
                                                 editor.match.spec.width,editor.match.spec.height)
                if not scene.enabled or not scene.cells:
                    raise AssertionError('Terrain could not be persisted in JSON')
                peer=ArenaSpec.from_dict(level_data(editor.match.spec))
                if peer.terrain != editor.match.spec.terrain:
                    raise AssertionError('Terrain was lost in LAN level data')
                editor.set_mode('select')
                editor.world.environment.cinematic.blast(0.,0.,1)
                for _ in range(7):editor.taskMgr.step()
                if not editor.world.environment.cinematic.bursts:
                    raise AssertionError('Flame/smoke/spark sprites not emitted')
                if args.scene3d_report:
                    args.scene3d_report.parent.mkdir(parents=True,exist_ok=True)
                    args.scene3d_report.write_text('SCENE3D_SMOKE_PASS\n',encoding='ascii')
                return 0
            except Exception:
                error=traceback.format_exc()
                if args.scene3d_report:
                    args.scene3d_report.parent.mkdir(parents=True,exist_ok=True)
                    args.scene3d_report.write_text('SCENE3D_SMOKE_FAIL\n'+error,encoding='utf-8')
                if sys.stderr is not None:print(error,file=sys.stderr)
                return 1
            finally:
                if editor is not None:editor.destroy()
    if args.character_preview:
        from tools.character_turntable import Viewer
        viewer=Viewer(team=args.character_team,model=args.character_model,initial_clip=args.character_clip)
        try:viewer.run()
        finally:viewer.destroy()
        return 0
    if args.scene3d:
        if not args.level:
            parser.error('--scene3d requires --level project.json')
        from editor.scene3d import main as scene_main
        scene_main(args.level)
        return 0
    if not args.game and not args.smoke_test and not args.preview:
        try:
            from editor.studio import main as studio_main
            studio_main()
            return 0
        except Exception:
            error=traceback.format_exc()
            logdir=Path.home()/'BehzadColorStudio'
            logdir.mkdir(parents=True,exist_ok=True)
            (logdir/'editor_error.log').write_text(error,encoding='utf-8')
            if sys.stderr is not None:
                try:
                    print(error,file=sys.stderr)
                except OSError:
                    pass
            return 1
    app = None
    try:
        from game.app import BehzadColorTerritory
        app = BehzadColorTerritory(level_path=args.level)
        if args.graphics_quality:
            app.game_settings['graphics_quality']=args.graphics_quality
        if args.preview:
            app.begin_match()
            app.match.paused=True
        if args.smoke_test:
            scene_path = ((args.smoke_report.parent / 'arena_smoke.png')
                          if args.smoke_report else (Path.home() / 'BehzadColorTerritory' / 'arena_smoke.png'))
            smoke_test(app, scene_path)
            if args.smoke_metrics:
                from game.core.gpu_smoke import collect_render_sample
                collect_render_sample(app,args.smoke_metrics)
            app.destroy()
            app = None
            if args.smoke_report:
                args.smoke_report.write_text('GRAPHICS_SMOKE_PASS\n', encoding='ascii')
            return 0
        app.run()
        return 0
    except Exception:
        error = traceback.format_exc()
        logdir = Path.home() / 'BehzadColorTerritory'
        logdir.mkdir(parents=True, exist_ok=True)
        (logdir / 'last_error.log').write_text(error, encoding='utf-8')
        if sys.stderr is not None:
            try:
                print(error, file=sys.stderr)
            except OSError:
                pass
        if not args.smoke_test:
            try:
                import ctypes
                ctypes.windll.user32.MessageBoxW(
                    0, 'Game launch failed. See: ' + str(logdir / 'last_error.log'),
                    'Behzad Color Territory', 0x10)
            except Exception:
                pass
        return 1
    finally:
        # Clean up on *all* exit paths, including a closed normal game window.
        if app is not None:
            try:
                app.destroy()
            except Exception:
                pass


if __name__ == '__main__':
    # A copied project may be launched directly with an older .venv; never
    # wait until the first GLB character is spawned to discover missing gltf.
    if sys.platform == 'win32' and not getattr(sys, 'frozen', False):
        from tools.runtime_preflight import ensure_runtime, RuntimeDependencyError
        try:
            ensure_runtime(install=True)
        except RuntimeDependencyError as exc:
            print('[BEHZAD] Dependency setup failed: ' + str(exc), file=sys.stderr)
            raise SystemExit(12)
    raise SystemExit(main())
