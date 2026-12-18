"""Windows installer, test runner and PyInstaller release transaction (0.7.0 R1).

Standard-library bootstrap: launched by BUILD_WINDOWS.bat with CPython 3.12 x64.
Failed builds never replace an existing good executable.
"""
from __future__ import annotations

import argparse
from collections import deque
from datetime import datetime
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / '.venv'
VENV_PY = VENV / 'Scripts' / 'python.exe'
LOGFILE = ROOT / 'build' / 'windows_build.log'
STAGED = ROOT / 'build' / '_release' / 'BehzadColorStudio'
LIVE = ROOT / 'dist' / 'BehzadColorTerritory'
BACKUP = ROOT / 'dist' / '_previous_good'
LATEST_POINTER = ROOT / 'dist' / 'latest_release.txt'
EXE_NAME = 'BehzadColorStudio.exe'
BUILD_VERSION = '0.17.11.2'
# PyInstaller resolves generated .spec datas relative to the .spec directory.
# Keep the spec alongside main.py/assets/levels/config, NOT in build/spec.
SPEC_DIR = ROOT


class BuildError(Exception):
    pass


def is_python_compatible() -> bool:
    return (sys.version_info[:2] == (3, 12) and sys.maxsize > 2**32
            and sys.platform == 'win32')


def expected_python_version() -> str:
    return 'CPython 3.12, 64-bit, Windows'


def builder_args(python: Path) -> list[str]:
    """Arguments for a clean, standalone, directory-based game release."""
    return [str(python), '-m', 'PyInstaller', '--noconfirm', '--clean',
            '--onedir', '--windowed', '--name', 'BehzadColorStudio',
            '--icon', str(ROOT / 'assets' / 'branding' / 'icon.ico'),
            '--collect-all', 'panda3d', '--collect-submodules', 'direct',
            '--collect-all', 'gltf', '--collect-all', 'simplepbr',
            '--hidden-import', 'gltf._loader',
            '--hidden-import', 'PIL.JpegImagePlugin',
            '--hidden-import', 'PIL.PngImagePlugin',
            '--hidden-import', 'editor.scene3d',
            '--hidden-import', 'editor.particle_window',
            '--hidden-import', 'editor.character_window',
            '--hidden-import', 'editor.physics_window',
            '--hidden-import', 'editor.logic_window',
            '--hidden-import', 'editor.ai_window',
            '--hidden-import', 'editor.cinematic_window',
            '--hidden-import', 'editor.performance_window',
            '--hidden-import', 'tools.character_turntable',
            '--add-data', f'{ROOT / "assets"}{os.pathsep}assets',
            '--add-data', f'{ROOT / "levels"}{os.pathsep}levels',
            '--add-data', f'{ROOT / "config"}{os.pathsep}config',
            '--distpath', str(ROOT / 'build' / '_release'),
            '--workpath', str(ROOT / 'build' / '_pyinstaller'),
            '--specpath', str(SPEC_DIR),
            str(ROOT / 'main.py')]


def ensure_dirs() -> None:
    LOGFILE.parent.mkdir(parents=True, exist_ok=True)


def check_packaging_inputs() -> None:
    """Guard against mismatched .spec location and missing data directories.

    When PyInstaller emits relative data paths, it reads them from SPEC_DIR.
    Creating the spec in build/spec caused it to look for build/spec/assets.
    """
    if SPEC_DIR.resolve() != ROOT.resolve():
        raise BuildError(f'Spec directory must equal project root: {ROOT}, got {SPEC_DIR}')
    mandatory = (ROOT / 'main.py', ROOT / 'assets', ROOT / 'levels',
                 ROOT / 'config', ROOT / 'assets' / 'branding' / 'icon.ico',
                 ROOT / 'assets' / 'branding' / 'splash.jpg',
                 ROOT / 'assets' / 'textures' / 'glow_particle.png',
                 ROOT / 'assets' / 'textures' / 'ocean_detail.png',
                 ROOT / 'assets' / 'shaders' / 'ocean.frag',
                 ROOT / 'assets' / 'textures' / 'fire_sheet.png',
                 ROOT / 'assets' / 'textures' / 'soft_smoke.png',
                 ROOT / 'assets' / 'textures' / 'rain_drop.png',
                 ROOT / 'assets' / 'textures' / 'spark.png',
                 ROOT / 'assets' / 'textures' / 'soft_contact_shadow.png',
                 *(ROOT / 'assets' / 'textures' / 'materials' / f'{key}.png'
                   for key in ('checker','stone','brushed','grid','stripes')),
                 ROOT / 'assets' / 'models' / 'robots' / 'manifest.json',
                 ROOT / 'assets' / 'models' / 'robots' / 'Player.glb',
                 ROOT / 'assets' / 'models' / 'robots' / 'Enemy.glb',
                 ROOT / 'assets' / 'ui' / 'lobby_arena_preview.png',
                 ROOT / 'doc' / 'ROADMAP_FA.md',
                 ROOT / 'levels' / 'ai_showcase.json',
                 ROOT / 'levels' / 'cinematic_showcase.json')
    missing = [str(path) for path in mandatory if not path.exists()]
    if missing:
        raise BuildError('Missing EXE inputs: ' + ', '.join(missing))



def configure_console_utf8() -> None:
    """Prevent Windows code-page failures while reporting subprocess errors.

    The build GUI reads UTF-8 from a pipe, but Python on Windows may choose
    cp1252 for its redirected stdout. U+FFFD from error-decoding a test run is
    not cp1252 encodable; printing it used to abort the build reporter itself.
    """
    for stream in (sys.stdout, sys.stderr):
        if stream is None:
            continue
        reconfigure = getattr(stream, 'reconfigure', None)
        if callable(reconfigure):
            try:
                reconfigure(encoding='utf-8', errors='backslashreplace')
            except (OSError, ValueError, TypeError):
                pass


def utf8_subprocess_env() -> dict[str, str]:
    """Make Python test/PyInstaller output deterministic across Windows locales."""
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8:backslashreplace'
    env['PYTHONUTF8'] = '1'
    return env


def execute(log, label: str, args: list[str], *, failure_hint: str = '') -> None:
    """Live log to file; print actionable last lines on failure, not just a path."""
    print(f'\n[BEHZAD] {label}', flush=True)
    log.write(f'\n==== {label} ====\n$ {subprocess.list2cmdline(args)}\n')
    log.flush()
    recent: deque[str] = deque(maxlen=32)
    try:
        proc = subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True,
                                encoding='utf-8', errors='replace', bufsize=1,
                                env=utf8_subprocess_env())
        assert proc.stdout is not None
        for line in proc.stdout:
            log.write(line)
            log.flush()
            recent.append(line.rstrip())
        code = proc.wait()
    except OSError as e:
        raise BuildError(f'{label}: could not run command: {e}') from e
    if code:
        print(f'\n[ERROR] {label} failed (exit code {code}).')
        print('----- Last log lines -----')
        for line in recent:
            print(line)
        print('--------------------------')
        if failure_hint:
            print('Suggestion:', failure_hint)
        raise BuildError(f'{label}: exit code {code}')


def python_env(log, *, source_only: bool) -> None:
    if not VENV_PY.exists():
        if VENV.exists():
            raise BuildError('An incomplete .venv exists. Rename .venv and rerun.')
        execute(log, 'Creating Python virtual environment',
                [sys.executable, '-m', 'venv', str(VENV)],
                failure_hint='Check that Python 3.12 includes the standard venv and ensurepip modules.')
    execute(log, 'Checking virtual environment version',
            [str(VENV_PY), '-c',
             'import sys; assert sys.version_info[:2] == (3,12) and sys.maxsize > 2**32, '
             '"The existing .venv is not Python 3.12 x64"'],
            failure_hint='Rename .venv and rerun to create a fresh Python 3.12 x64 environment.')
    # Pip is sometimes missing from an interrupted or incomplete venv.
    try:
        execute(log, 'Checking pip', [str(VENV_PY), '-m', 'pip', '--version'])
    except BuildError:
        execute(log, 'Repairing pip', [str(VENV_PY), '-m', 'ensurepip', '--upgrade'])
    depfile = ROOT / ('requirements-runtime.txt' if source_only else 'requirements.txt')
    execute(log, 'Installing dependencies',
            [str(VENV_PY), '-m', 'pip', 'install', '--disable-pip-version-check',
             '--prefer-binary', '--only-binary=:all:', '-r', str(depfile)],
            failure_hint='Check network/SSL/proxy access to pypi.org, or copy compatible wheels into your pip cache.')


def test_environment(log, *, source_only: bool) -> None:
    execute(log, 'Running automated regression tests',
            [str(VENV_PY), '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_*.py', '-v'])
    execute(log, 'Verifying GLB skeletal transitions with authored animation clips',
            [str(VENV_PY),str(ROOT/'tools'/'animation_diagnostics.py'),
             '--report',str(ROOT/'build'/'animation_blend_report.json')])
    execute(log, 'Verifying both GLB materials and visual orientations',
            [str(VENV_PY),str(ROOT/'tools'/'character_appearance_check.py')])
    execute(log, 'Verifying both supplied embedded GLB character assets',
            [str(VENV_PY), str(ROOT/'tools'/'verify_models.py'), '--live'])
    execute(log, 'Live Panda3D Enemy PBR colour smoke test (must NOT render black)',
            [str(VENV_PY), str(ROOT/'tools'/'character_turntable.py'),
             '--smoke-output', str(ROOT/'build'/'character_material_smoke.png')],
            failure_hint='The Enemy is still dark in the GPU preview. Keep last working EXE and send build/character_material_smoke.png.')
    execute(log, 'Host-authoritative LAN gameplay roundtrip on loopback',
            [str(VENV_PY), str(ROOT/'tools'/'lan_gameplay_check.py'), '--selftest',
             '--report', str(ROOT/'build'/'lan_gameplay_selftest.json')])
    import_line = 'import panda3d.core; import direct.showbase.ShowBase; import PIL.Image; import PIL.ImageTk; import tkinter; import gltf; import simplepbr'
    if not source_only:
        import_line += '; import PyInstaller'
    execute(log, 'Checking installed graphics, image decoder and packaging imports',
            [str(VENV_PY), '-c', import_line + '; print("Import verification OK")'])



def verify_staged_assets() -> None:
    """Do not publish releases with incomplete data or missing graphics."""
    exe = STAGED / EXE_NAME
    if not exe.is_file():
        raise BuildError(f'PyInstaller did not generate {exe}')
    relative_assets = [Path('config/game.json'), Path('levels/island01.json'), Path('levels/neon_city.json'), Path('levels/prism_gardens.json'), Path('levels/survival_arena.json'), Path('levels/territory_rush.json'), Path('levels/score_race.json'),
                       Path('assets/branding/splash.jpg'),
                       Path('assets/music/color_sky_loop.wav'),
                       Path('assets/sounds/color_bomb.wav'),
                       *(Path(f'assets/sounds/power_{name}.wav') for name in ('spray','shield','speed','trap','chain')), 
                       Path('assets/textures/glow_particle.png'),
                       Path('assets/textures/spark.png'),
                       Path('assets/textures/ocean_detail.png'),
                       Path('assets/textures/soft_contact_shadow.png'),
                       *(Path(f'assets/textures/materials/{key}.png')
                         for key in ('checker','stone','brushed','grid','stripes')),
                       Path('levels/material_showcase.json'),
                       Path('levels/particle_showcase.json'),
                       Path('levels/physics_showcase.json'),
                       Path('assets/models/robots/manifest.json'),
                       Path('assets/models/robots/Player.glb'),
                       Path('assets/models/robots/Enemy.glb'),
                       Path('assets/ui/lobby_arena_preview.png'),
                       Path('assets/textures/ocean_normal.png'),
                       Path('assets/shaders/ocean.frag'),
                       Path('assets/shaders/ocean.vert')]
    source_images = [p for p in (ROOT / 'assets' / 'ui').glob('*.png')]
    if not source_images:
        raise BuildError('UI PNG images are absent from source checkout')
    relative_assets.extend(p.relative_to(ROOT) for p in source_images)
    data_roots = (STAGED / '_internal', STAGED)
    if not any(all((base / rel).is_file() for rel in relative_assets)
               for base in data_roots):
        raise BuildError('Staged EXE is missing graphics, config, or level data. Previous EXE untouched.')


def smoke_test_staged_exe(log) -> None:
    """Actually start the freshly compiled EXE before promoting it.

    This catches startup failures that a successful PyInstaller exit code
    cannot detect (JPEG decoder, Panda3D startup, DirectGUI, scene setup).
    """
    verify_staged_assets()
    report = ROOT / 'build' / '_staged_smoke_report.txt'
    scene_capture = ROOT / 'build' / 'arena_smoke.png'
    report.unlink(missing_ok=True)
    scene_capture.unlink(missing_ok=True)
    metrics=ROOT / 'build' / 'render_smoke_balanced.json'
    metrics.unlink(missing_ok=True)
    cmd = [str(STAGED / EXE_NAME), '--smoke-test', '--smoke-report', str(report),
           '--smoke-metrics', str(metrics)]
    label = 'Verifying staged EXE by launching the graphics and UI'
    print(f'\n[BEHZAD] {label}', flush=True)
    log.write(f'\n==== {label} ====\n$ {subprocess.list2cmdline(cmd)}\n')
    log.flush()
    try:
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=90)
    except subprocess.TimeoutExpired as exc:
        raise BuildError('Staged EXE did not finish its graphics smoke test within 90 seconds.') from exc
    except OSError as exc:
        raise BuildError(f'Could not launch staged EXE: {exc}') from exc
    output = (result.stdout or '') + (result.stderr or '')
    if output:
        log.write(output)
    log.write(f'Staged smoke process exit code: {result.returncode}\n')
    log.flush()
    if result.returncode != 0 or not report.is_file() or report.read_text(encoding='ascii').strip() != 'GRAPHICS_SMOKE_PASS':
        crash_log = Path.home() / 'BehzadColorTerritory' / 'last_error.log'
        if crash_log.is_file():
            recent_error = '\n'.join(crash_log.read_text(encoding='utf-8', errors='replace').splitlines()[-20:])
            log.write(f'\n==== STAGED RUNTIME TRACEBACK ====\n{recent_error}\n')
            print('----- Last staged EXE traceback -----')
            print(recent_error)
            print('-------------------------------------')
        raise BuildError('EXE compiled but FAILED the live graphics/UI startup test. '
                         'The previous release was preserved. Check '
                         r'%USERPROFILE%\BehzadColorTerritory\last_error.log.')
    if not scene_capture.is_file():
        raise BuildError('Graphics smoke test did not produce a scene screenshot.')
    from game.core.gpu_smoke import validate_render_report
    try:validate_render_report(metrics,quality='balanced')
    except (ValueError,OSError,KeyError) as exc:
        raise BuildError('Real staged GPU-window frame sample absent: '+str(exc)) from exc
    print('[BEHZAD] Staged EXE graphics/UI smoke test passed.', flush=True)
    smoke_test_second_theme(log)
    smoke_test_storm_theme(log)
    smoke_test_prism_theme(log)
    smoke_test_survival_theme(log)
    smoke_test_high_quality(log)
    print(f'[BEHZAD] Verified arena screenshot: {scene_capture}', flush=True)
    log.write(f'Arena screenshot: {scene_capture}\n')

def smoke_test_high_quality(log) -> None:
    """Exercise High graphics tier in a separate new-EXE process.

    The renderer may safely disable hardware shadow mapping on unsupported GPUs.
    The success gate is launching/rendering without a crash, not a claim of
    physically accurate shadows or improved FPS on the user's graphics card.
    """
    report=ROOT/'build'/'high_graphics_smoke_report.txt'
    report.unlink(missing_ok=True)
    metrics=ROOT/'build'/'render_smoke_high.json'
    metrics.unlink(missing_ok=True)
    cmd=[str(STAGED/EXE_NAME),'--smoke-test','--level','neon_city.json',
         '--graphics-quality','high','--smoke-report',str(report),
         '--smoke-metrics',str(metrics)]
    log.write('\n==== Verifying optional high-quality shadows ====\n$ '+subprocess.list2cmdline(cmd)+'\n')
    log.flush()
    try:
        result=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True,
                              encoding='utf-8',errors='replace',timeout=90)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise BuildError(f'High-quality graphics smoke failed: {exc}') from exc
    log.write((result.stdout or '')+(result.stderr or ''))
    log.flush()
    if result.returncode or not report.is_file() or 'GRAPHICS_SMOKE_PASS' not in report.read_text(encoding='ascii'):
        raise BuildError('High-quality graphics could not start; older release retained.')
    from game.core.gpu_smoke import validate_render_report
    try:validate_render_report(metrics,quality='high')
    except (ValueError,OSError,KeyError) as exc:
        raise BuildError('High-quality real frame sample is invalid: '+str(exc)) from exc
    print('[BEHZAD] High-quality graphics smoke process completed.',flush=True)


def smoke_test_second_theme(log) -> None:
    """Do not publish if only the default arena works and neon map crashes."""
    report=ROOT/'build'/'_staged_neon_smoke_report.txt'
    report.unlink(missing_ok=True)
    cmd=[str(STAGED/EXE_NAME),'--smoke-test','--level','neon_city.json',
         '--smoke-report',str(report)]
    log.write(f'\n==== Verifying alternate visual theme ====\n$ {subprocess.list2cmdline(cmd)}\n')
    log.flush()
    try:
        result=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True,
                              encoding='utf-8',errors='replace',timeout=90)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise BuildError(f'Alternate environment failed to start: {exc}') from exc
    log.write((result.stdout or '')+(result.stderr or ''))
    log.flush()
    if result.returncode or not report.is_file() or 'GRAPHICS_SMOKE_PASS' not in report.read_text(encoding='ascii'):
        raise BuildError('Neon City graphics smoke test failed. Old release preserved.')
    print('[BEHZAD] Neon City environment verified.',flush=True)



def smoke_test_storm_theme(log) -> None:
    """Exercise the rainy/foggy 0.7 map in the FROZEN EXE before publishing.

    This specifically catches mistakes in the Panda3D Fog bindings, which
    headless gameplay tests alone cannot discover on non-Windows systems.
    """
    report = ROOT / 'build' / '_staged_storm_smoke_report.txt'
    report.unlink(missing_ok=True)
    cmd = [str(STAGED / EXE_NAME), '--smoke-test', '--level', 'storm_arena.json',
           '--smoke-report', str(report)]
    label = 'Verifying storm arena, fog, rain and fire in staged Windows EXE'
    log.write(f'\n==== {label} ====\n$ {subprocess.list2cmdline(cmd)}\n')
    log.flush()
    try:
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=90)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise BuildError(f'Storm arena smoke launch failed: {exc}') from exc
    output = (result.stdout or '') + (result.stderr or '')
    if output:
        log.write(output)
    log.write(f'Storm arena smoke process exit code: {result.returncode}\n')
    log.flush()
    if (result.returncode != 0 or not report.is_file()
            or report.read_text(encoding='ascii').strip() != 'GRAPHICS_SMOKE_PASS'):
        crash_log = Path.home() / 'BehzadColorTerritory' / 'last_error.log'
        if crash_log.is_file():
            recent = '\n'.join(crash_log.read_text(encoding='utf-8', errors='replace').splitlines()[-28:])
            log.write(f'\n==== STORM RUNTIME TRACEBACK ====\n{recent}\n')
            print('----- Storm arena traceback -----')
            print(recent)
        raise BuildError('Storm Arena (fog / rain / flame) did not launch successfully '
                         'in the freshly packaged EXE. Previous release preserved.')
    print('[BEHZAD] Storm Arena with fog/rain verified in frozen EXE.', flush=True)


def smoke_test_survival_theme(log) -> None:
    """Prevent promotion if the new storm mode cannot render in the frozen EXE."""
    report=ROOT/'build'/'_staged_survival_smoke_report.txt'
    report.unlink(missing_ok=True)
    cmd=[str(STAGED/EXE_NAME),'--smoke-test','--level','survival_arena.json',
         '--smoke-report',str(report)]
    log.write(f'\n==== 0.9 survival / hazard graphics smoke ====\n$ {subprocess.list2cmdline(cmd)}\n')
    log.flush()
    try:
        result=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True,
                              encoding='utf-8',errors='replace',timeout=110)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise BuildError(f'Survival smoke launch failed: {exc}') from exc
    log.write((result.stdout or '')+(result.stderr or ''))
    log.flush()
    if result.returncode or not report.is_file() or report.read_text(encoding='ascii').strip()!='GRAPHICS_SMOKE_PASS':
        raise BuildError('The freshly packaged 0.9 survival scene did not pass its real graphics smoke test. Old release retained.')
    print('[BEHZAD] Survival arena and storm hazards verified in frozen EXE.',flush=True)


def smoke_test_prism_theme(log) -> None:
    """Frozen GPU path must initialize the 0.8 theme and interactive devices."""
    report=ROOT/'build'/'_staged_prism_smoke_report.txt'
    report.unlink(missing_ok=True)
    cmd=[str(STAGED/EXE_NAME),'--smoke-test','--level','prism_gardens.json',
         '--smoke-report',str(report)]
    log.write(f'\n==== 0.8 prism garden / AI / interactive graphics smoke ====\n$ {subprocess.list2cmdline(cmd)}\n')
    log.flush()
    try:
        result=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True,
                              encoding='utf-8',errors='replace',timeout=90)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise BuildError(f'Prism Garden smoke launch failed: {exc}') from exc
    log.write((result.stdout or '')+(result.stderr or ''))
    log.flush()
    if result.returncode or not report.is_file() or report.read_text(encoding='ascii').strip()!='GRAPHICS_SMOKE_PASS':
        raise BuildError('Prism Garden/AI smoke test FAILED. Old EXE remains untouched.')
    print('[BEHZAD] Prism Garden, AI and interactive devices verified in staged EXE.',flush=True)


def smoke_test_editor(log) -> None:
    """Validate frozen Tk editor, reporting to a file for --windowed EXEs.

    A Windows PyInstaller --windowed build may have sys.stdout=None.  Do not
    interpret empty stdout as an editor failure or rely on Python source code
    existing inside the compiled EXE.  Require a fresh successful report.
    """
    report = ROOT / 'build' / '_staged_editor_smoke_report.txt'
    report.unlink(missing_ok=True)
    cmd = [str(STAGED / EXE_NAME), '--editor-smoke',
           '--editor-smoke-report', str(report)]
    label = 'Verifying staged EXE editor window initialization'
    log.write(f'\n==== {label} ====\n$ {subprocess.list2cmdline(cmd)}\n')
    log.flush()
    try:
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=40)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise BuildError(f'Cannot validate editor UI: {exc}') from exc
    output = (result.stdout or '') + (result.stderr or '')
    if output:
        log.write(output)
    content = report.read_text(encoding='utf-8', errors='replace') if report.is_file() else ''
    log.write(f'Editor smoke process exit code: {result.returncode}\n'
              f'Editor smoke report: {content or "(missing)"}\n')
    log.flush()
    expected = {'RTL_BASIC_PASS', 'RTL_RENDER_PASS', 'EDITOR_SMOKE_PASS'}
    if result.returncode != 0 or not expected.issubset(set(content.splitlines())):
        error_log = Path.home() / 'BehzadColorStudio' / 'editor_error.log'
        if error_log.is_file():
            recent = '\n'.join(error_log.read_text(encoding='utf-8', errors='replace').splitlines()[-25:])
            log.write(f'\n==== EDITOR TRACEBACK ====\n{recent}\n')
            print(recent)
        raise BuildError('The compiled editor failed its frozen UI startup test. '
                         'Check build/windows_build.log and %USERPROFILE%\\BehzadColorStudio\\editor_error.log.')
    print('[BEHZAD] Editor startup verified (frozen report).', flush=True)


def smoke_test_scene3d(log) -> None:
    """Test direct 3D painting, JSON save/undo and flame emission in *frozen* EXE."""
    report=ROOT/'build'/'_staged_scene3d_report.txt'
    report.unlink(missing_ok=True)
    cmd=[str(STAGED/EXE_NAME),'--scene3d-smoke','--scene3d-report',str(report)]
    log.write('\n==== Verifying 3D editor in staged Windows EXE ====\n$ '+subprocess.list2cmdline(cmd)+'\n')
    log.flush()
    try:
        proc=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True,
                      encoding='utf-8',errors='replace',timeout=85)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise BuildError(f'3D editor startup could not be validated: {exc}') from exc
    log.write((proc.stdout or '')+(proc.stderr or ''))
    report_data=report.read_text(encoding='utf-8',errors='replace') if report.is_file() else ''
    log.write('3D editor report: '+report_data+'\n')
    log.flush()
    if proc.returncode or 'SCENE3D_SMOKE_PASS' not in report_data:
        raise BuildError('Direct 3D painting or cinematic effects failed in the frozen EXE. Old release retained.')
    print('[BEHZAD] 3D authoring/particle smoke verified in staged EXE.',flush=True)

def transaction(log) -> Path:
    """Publish to an IMMUTABLE versioned directory, never rename a running EXE.

    The previous builder tried to rename dist/BehzadColorTerritory while the
    old program was running, producing WinError 5. Windows prevents moving an
    executable that has an active image mapping. Versioned releases avoid it.
    """
    verify_staged_assets()
    destination_dir=ROOT/'dist'
    destination_dir.mkdir(parents=True,exist_ok=True)
    stem=f'BehzadColorStudio_{BUILD_VERSION.replace(".", "_")}_{datetime.now():%Y%m%d_%H%M%S}'
    candidate=destination_dir/stem
    attempt=1
    while candidate.exists():
        candidate=destination_dir/f'{stem}_{attempt}'
        attempt+=1
    try:
        STAGED.rename(candidate)
    except OSError as e:
        raise BuildError(f'Could not publish to new folder {candidate}: {e}') from e
    tmp_pointer=LATEST_POINTER.with_suffix('.tmp')
    try:
        tmp_pointer.write_text(candidate.name+'\n',encoding='utf-8')
        tmp_pointer.replace(LATEST_POINTER)
    except OSError as e:
        raise BuildError(f'New EXE is safe at {candidate}, but the current-release pointer could not be updated: {e}') from e
    log.write(f'EXE READY: {candidate / EXE_NAME}\n')
    print(f'\n[SUCCESS] Latest tested EXE: {candidate / EXE_NAME}')
    print('[SUCCESS] Older game folders left unchanged and usable.')
    # Keep newest two immutable releases; a running older EXE can remain locked.
    # Never fail a successful build just because an older copy cannot be deleted.
    all_versions=sorted(destination_dir.glob('BehzadColorStudio_*'),key=lambda p:p.stat().st_mtime,reverse=True)
    for old in all_versions[2:]:
        if not old.is_dir() or old == candidate:continue
        try:
            shutil.rmtree(old)
        except OSError:
            print('[NOTE] Old running release preserved:',old.name)
    return candidate



def smoke_test_every_map(log) -> None:
    """All shipped maps must run with BOTH GLBs or the release is rejected.

    Model filenames and character creation share Robot() with F5, F7, solo,
    local and LAN matches, so this covers accidental per-map fallback.
    """
    maps=sorted((ROOT/'levels').glob('*.json'))
    if not maps:
        raise BuildError('No map files found for all-map character smoke test')
    for index,level in enumerate(maps):
        report=ROOT/'build'/f'_all_maps_character_{index}.txt'
        report.unlink(missing_ok=True)
        args=[str(STAGED/EXE_NAME),'--smoke-test','--level',level.name,
              '--smoke-report',str(report)]
        log.write(f'\n==== Verifying BOTH GLBs in map {level.name} ====\n$ '
                  +subprocess.list2cmdline(args)+'\n');log.flush()
        try:
            result=subprocess.run(args,cwd=ROOT,capture_output=True,text=True,
                                  encoding='utf-8',errors='replace',timeout=120)
        except (OSError,subprocess.TimeoutExpired) as exc:
            raise BuildError(f'All-map GLB smoke could not finish: {level.name}: {exc}') from exc
        log.write((result.stdout or '')+(result.stderr or ''))
        log.flush()
        if (result.returncode or not report.is_file() or
            report.read_text(encoding='ascii',errors='replace').strip()!='GRAPHICS_SMOKE_PASS'):
            raise BuildError('GLB/lobby/scene startup FAILED in map '+level.name+
                             '. Old release preserved. See build/windows_build.log and last_error.log.')
        print('[BEHZAD] Model/animation startup verified in:',level.name,flush=True)



def export_game_from_editor(request_path: Path) -> int:
    """Separate game-only build; editor's latest_release.txt is never modified."""
    # Running as tools\windows_builder.py places tools/ (not project root)
    # first on sys.path. Include the source root before importing packages.
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from tools.game_export import ExportRequest, validate_request, run_export
    logpath = ROOT / 'build' / 'game_export.log'
    logpath.parent.mkdir(parents=True, exist_ok=True)
    with logpath.open('w', encoding='utf-8') as log:
        try:
            if not is_python_compatible():
                raise BuildError(f'Required: {expected_python_version()}; got {sys.version} on {sys.platform}.')
            validate_request(ExportRequest.from_json(request_path))
            python_env(log, source_only=False)
            execute(log, 'Running game regression tests before exporting',
                    [str(VENV_PY), '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_*.py'])
            run_export(request_path, log, VENV_PY, execute)
            log.write('RESULT: SUCCESS\n')
            return 0
        except (BuildError, ValueError, OSError, ImportError) as err:
            print('[GAME EXPORT FAILED]', str(err), flush=True)
            log.write('RESULT: FAILED\nERROR: ' + str(err) + '\n')
            return 1
        except Exception:
            details = traceback.format_exc()
            log.write('RESULT: FAILED\n' + details + '\n')
            print(details, flush=True)
            return 1

def main() -> int:
    configure_console_utf8()
    parser = argparse.ArgumentParser()
    parser.add_argument('--source-only', action='store_true',
                        help='Install dependencies, run tests, launch game without PyInstaller')
    parser.add_argument('--export-game-config', type=Path, default=None,
                        help='Build a standalone game using an editor export request')
    args = parser.parse_args()
    if args.export_game_config is not None:
        return export_game_from_editor(args.export_game_config)
    ensure_dirs()
    with LOGFILE.open('w', encoding='utf-8', errors='replace') as log:
        log.write(f'Behzad Color Territory - Windows Build {BUILD_VERSION}\n')
        print(f'[BEHZAD] Builder version {BUILD_VERSION}', flush=True)
        log.write(f'Started: {datetime.now().isoformat(timespec="seconds")}\n')
        log.write(f'Root: {ROOT}\nPython: {sys.executable}\n')
        try:
            if not is_python_compatible():
                raise BuildError(f'Required: {expected_python_version()}; got {sys.version} on {sys.platform}.')
            python_env(log, source_only=args.source_only)
            test_environment(log, source_only=args.source_only)
            if args.source_only:
                print('\n[BEHZAD] Starting the editor from source (EXE compilation skipped).')
                execute(log, 'Launching Behzad Color Studio', [str(VENV_PY), str(ROOT / 'main.py')])
            else:
                check_packaging_inputs()
                # Do not remove a known good release until the new release has been checked.
                stage_root = ROOT / 'build' / '_release'
                if stage_root.exists():
                    shutil.rmtree(stage_root)
                execute(log, 'Compiling Windows EXE with PyInstaller', builder_args(VENV_PY),
                        failure_hint='If the error relates to hooks or DLLs, attach build/windows_build.log.')
                smoke_test_staged_exe(log)
                smoke_test_editor(log)
                smoke_test_scene3d(log)
                smoke_test_every_map(log)
                transaction(log)
            log.write('\nRESULT: SUCCESS\n')
            return 0
        except (BuildError, OSError) as err:
            print(f'\n[BUILD FAILED] {err}')
            print(f'Full log: {LOGFILE}')
            print('An existing good EXE has not been replaced.')
            log.write(f'\nRESULT: FAILED\nERROR: {err}\n')
            return 1
        except Exception:
            tb = traceback.format_exc()
            print(tb)
            log.write(f'\nRESULT: FAILED\n{tb}')
            return 1


if __name__ == '__main__':
    raise SystemExit(main())
