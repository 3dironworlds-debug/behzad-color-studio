"""Dedicated standalone Windows game entrypoint; never opens Behzad Color Studio.

The packaged ``export_manifest.json`` is release metadata. The existing lobby,
LAN, physics, GLB actors, audio and menus remain in game.app.
"""
from __future__ import annotations
from game.ui.language import set_language

import argparse
import json
from pathlib import Path
import sys
import traceback

from game.core.resources import resource


def release_metadata() -> dict:
    path = Path(resource('export_manifest.json'))
    if not path.is_file():
        raise RuntimeError('The standalone game export manifest is missing')
    metadata = json.loads(path.read_text(encoding='utf-8'))
    if metadata.get('format') != 1 or not isinstance(metadata.get('title'), str):
        raise ValueError('The standalone game export manifest is invalid')
    return metadata


def choose_level(name: str | None, selected: list[str]) -> Path | None:
    """Confine map CLI names to the maps included in this standalone release."""
    if name is None:
        return None  # Without --level, the actual game lobby can switch maps.
    if name not in selected or Path(name).name != name:
        raise ValueError('The requested level is not included in this game release')
    path = Path(resource('levels', name))
    if not path.is_file():
        raise ValueError('The selected level file is missing')
    return path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Behzad Color Territory - standalone game')
    parser.add_argument('--level', default=None, help='Bundled JSON map filename')
    parser.add_argument('--smoke-test', action='store_true')
    parser.add_argument('--smoke-report', type=Path, default=None)
    parser.add_argument('--language', choices=('fa','en'), default=None, help='Display language (default: Persian; inherits BCT_LANGUAGE)')
    args = parser.parse_args(argv)
    if args.language is not None:
        set_language(args.language)
    app = None
    try:
        metadata = release_metadata()
        selected = metadata.get('levels')
        if not isinstance(selected, list) or not selected or not all(isinstance(s, str) for s in selected):
            raise ValueError('Standalone export contains no valid level list')
        VALID_MODES = ('local_two_players', 'solo_ai', 'lan')
        modes = metadata.get('modes')
        if not isinstance(modes, list) or not modes or len(set(modes)) != len(modes) or any(mode not in VALID_MODES for mode in modes):
            raise ValueError('Invalid standalone game mode selection')
        files = sorted(p.name for p in Path(resource('levels')).glob('*.json'))
        if sorted(selected) != files:
            raise ValueError('Bundled levels differ from the release manifest')
        level = choose_level(args.level, selected)
        from game.app import BehzadColorTerritory
        app = BehzadColorTerritory(level_path=level)
        app.available_modes = tuple(modes)
        if 'local_two_players' not in modes and 'solo_ai' in modes:
            app.lobby.set_mode('solo_ai')
        from panda3d.core import WindowProperties
        properties = WindowProperties()
        properties.setTitle(metadata['title'])
        app.win.requestProperties(properties)
        if args.smoke_test:
            # This is a REAL Panda3D/GPU launch, not a source/static smoke.
            if not app.lobby.maps or app.ui.mode != 'splash':
                raise AssertionError('Standalone game did not initialize the lobby/splash')
            app.ui.build_menu()
            app.show_lobby()
            if app.ui.mode != 'lobby':
                raise AssertionError('Standalone game lobby was not displayed')
            app.begin_match()
            if app.world is None or app.match is None or len(app.runners) != 2:
                raise AssertionError('Standalone match could not initialize')
            # Check the actually selected GLBs, not hard-coded original names;
            # both original GLBs remain bundled and available for rollback.
            from game.player.rigged_assets import load_manifest
            expected = load_manifest(Path(resource('assets','models','robots')))
            for number in (1, 2):
                robot = app.runners[number]
                spec = expected[number]
                if robot.skinned_actor is None or robot.rig_spec.model != spec.model:
                    raise AssertionError('Required GLB actor was not loaded: ' + spec.model.name)
                if not set(spec.clips.values()).issubset(set(map(str,robot.skinned_actor.getAnimNames()))):
                    raise AssertionError('Selected GLB is missing its embedded animation clips')
            for _ in range(5):
                app.taskMgr.step()
            if args.smoke_report:
                args.smoke_report.parent.mkdir(parents=True, exist_ok=True)
                args.smoke_report.write_text('STANDALONE_GPU_PASS\n', encoding='ascii')
            return 0
        app.run()
        return 0
    except Exception:
        details = traceback.format_exc()
        error_dir = Path.home() / 'BehzadColorTerritory'
        error_dir.mkdir(parents=True, exist_ok=True)
        (error_dir / 'standalone_error.log').write_text(details, encoding='utf-8')
        if args.smoke_report:
            args.smoke_report.parent.mkdir(parents=True, exist_ok=True)
            args.smoke_report.write_text('STANDALONE_GPU_FAIL\n' + details, encoding='utf-8')
        if sys.stderr:
            print(details, file=sys.stderr)
        if not args.smoke_test and sys.platform == 'win32':
            try:
                import ctypes
                ctypes.windll.user32.MessageBoxW(0, 'Game launch failed. See standalone_error.log in BehzadColorTerritory under your home folder.',
                                                   'Behzad Color Territory', 0x10)
            except Exception:
                pass
        return 1
    finally:
        if app is not None:
            try:
                app.destroy()
            except Exception:
                pass


if __name__ == '__main__':
    raise SystemExit(main())
