"""Standalone, selected-map Windows game export for the dedicated Color Territory game.

This module's selection, staging, validation and packaging-plan functions are
portable. PyInstaller compilation and real GPU acceptance require Windows 64-bit
and the existing CPython 3.12 build environment.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import uuid

from editor.model import LevelDocument
from game.core.state import ArenaSpec

ROOT = Path(__file__).resolve().parents[1]
GAME_OUTPUT_ROOT = ROOT / 'dist' / 'Games'
FORMAT_VERSION = 1
VALID_MODES = ('local_two_players', 'solo_ai', 'lan')


class ExportError(ValueError):
    pass


@dataclass(frozen=True)
class ExportRequest:
    title: str
    exe_name: str
    levels: tuple[Path, ...]
    icon: Path | None = None
    splash: Path | None = None
    modes: tuple[str, ...] = VALID_MODES

    @classmethod
    def from_json(cls, request_file: str | Path) -> 'ExportRequest':
        data = json.loads(Path(request_file).read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            raise ExportError('Export request must be a JSON object')
        return cls(title=data.get('title', ''), exe_name=data.get('exe_name', ''),
                   levels=tuple(Path(p) for p in data.get('levels', [])),
                   icon=Path(data['icon']) if data.get('icon') else None,
                   splash=Path(data['splash']) if data.get('splash') else None,
                   modes=tuple(data.get('modes', VALID_MODES)))


def checked_exe_name(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,47}', value):
        raise ExportError('EXE filename must start with A-Z and use only letters, digits, - or _ (max 48).')
    if value.upper() in {'CON', 'PRN', 'AUX', 'NUL', 'COM1', 'LPT1'}:
        raise ExportError('Reserved Windows EXE name')
    return value


def validate_request(request: ExportRequest) -> tuple[tuple[Path, str], ...]:
    if not isinstance(request.title, str) or not request.title.strip() or len(request.title) > 100:
        raise ExportError('Game title is missing or longer than 100 characters')
    checked_exe_name(request.exe_name)
    if not request.modes or len(request.modes) > 3 or len(set(request.modes)) != len(request.modes) or any(m not in VALID_MODES for m in request.modes):
        raise ExportError('Select at least one valid game mode without duplicates')
    if not (1 <= len(request.levels) <= 50):
        raise ExportError('Select from 1 to 50 maps for the standalone game')
    normalized = []
    seen = set()
    for path in request.levels:
        resolved = path.expanduser().resolve(strict=True)
        if not resolved.is_file() or resolved.suffix.lower() != '.json':
            raise ExportError('Selected map is not a JSON file: ' + str(path))
        # The map name is kept in the game lobby. Duplicate stems require
        # explicit rename, never silently overwrite one map with another.
        if resolved.name.lower() in seen:
            raise ExportError('Two selected maps share the same filename: ' + resolved.name)
        seen.add(resolved.name.lower())
        LevelDocument.load(resolved).validate()
        normalized.append((resolved, resolved.name))
    for extra, allowed in ((request.icon, {'.ico', '.png'}), (request.splash, {'.png', '.jpg', '.jpeg'})):
        if extra is not None:
            path = extra.expanduser().resolve(strict=True)
            if not path.is_file() or path.suffix.lower() not in allowed:
                raise ExportError('Unsupported image file: ' + str(extra))
            from PIL import Image
            with Image.open(path) as img:
                img.verify()
    return tuple(normalized)


def stage_resources(request: ExportRequest, stage: Path) -> dict:
    """Build a brand-new isolated payload; do not modify editor's own assets."""
    levels = validate_request(request)
    if stage.exists():
        raise ExportError('Export staging directory must not already exist')
    stage.mkdir(parents=True)
    shutil.copytree(ROOT / 'assets', stage / 'assets')
    shutil.copytree(ROOT / 'config', stage / 'config')
    target = stage / 'levels'
    target.mkdir()
    for original, name in levels:
        shutil.copy2(original, target / name)
    if request.icon:
        from PIL import Image
        with Image.open(request.icon) as img:
            img.convert('RGBA').save(stage / 'assets' / 'branding' / 'icon.ico', format='ICO',
                                    sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])
    if request.splash:
        from PIL import Image
        with Image.open(request.splash) as img:
            img.convert('RGB').save(stage / 'assets' / 'branding' / 'splash.jpg',
                                    format='JPEG', quality=93, optimize=True)
    manifest = {'format': FORMAT_VERSION, 'title': request.title.strip(),
                'exe_name': request.exe_name, 'levels': [name for _, name in levels],
                'modes': list(request.modes),
                'editor_version': '0.17.11.2'}
    (stage / 'export_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return manifest


def game_builder_args(python: Path, request: ExportRequest, stage: Path,
                      build_dir: Path) -> list[str]:
    """Use absolute datas: generated spec lives outside project source."""
    name = checked_exe_name(request.exe_name)
    return [str(python), '-m', 'PyInstaller', '--noconfirm', '--clean',
            '--onedir', '--windowed', '--name', name,
            '--paths', str(ROOT), '--icon', str(stage / 'assets' / 'branding' / 'icon.ico'),
            '--collect-all', 'panda3d', '--collect-submodules', 'direct',
            '--collect-all', 'gltf', '--collect-all', 'simplepbr',
            '--hidden-import', 'gltf._loader',
            '--hidden-import', 'PIL.JpegImagePlugin',
            '--hidden-import', 'PIL.PngImagePlugin',
            '--add-data', f'{stage / "assets"}{os.pathsep}assets',
            '--add-data', f'{stage / "levels"}{os.pathsep}levels',
            '--add-data', f'{stage / "config"}{os.pathsep}config',
            '--add-data', f'{stage / "export_manifest.json"}{os.pathsep}.',
            '--distpath', str(build_dir / 'dist'),
            '--workpath', str(build_dir / 'work'),
            '--specpath', str(build_dir / 'spec'), str(ROOT / 'release_game.py')]


def verify_staged_game(release_dir: Path, manifest: dict) -> None:
    exe_name = checked_exe_name(manifest['exe_name']) + '.exe'
    if not (release_dir / exe_name).is_file():
        raise ExportError('Compiled standalone EXE was not generated')
    payload = release_dir / '_internal'
    if not payload.is_dir():
        raise ExportError('PyInstaller onedir _internal folder is missing')
    required = ['export_manifest.json', 'config/game.json', 'assets/branding/splash.jpg',
                'assets/models/robots/Player.glb', 'assets/models/robots/Enemy.glb',
                'assets/shaders/ocean.frag', *('levels/' + name for name in manifest['levels'])]
    for name in required:
        if not (payload / name).is_file():
            raise ExportError('Missing required bundled file: ' + name)
    actual = json.loads((payload / 'export_manifest.json').read_text(encoding='utf-8'))
    if actual != manifest:
        raise ExportError('Bundled export manifest mismatch')
    actual_levels = sorted(p.name for p in (payload / 'levels').glob('*.json'))
    if sorted(manifest['levels']) != actual_levels:
        raise ExportError('Export has unselected or missing maps')


def publish_game(release_dir: Path, manifest: dict, root: Path = GAME_OUTPUT_ROOT) -> Path:
    """Only called after all standalone GPU smoke tests pass.

    Immutable unique directories mean even a failed build cannot delete or
    replace the preceding successful game or the editor's release pointer.
    """
    root.mkdir(parents=True, exist_ok=True)
    stem = manifest['exe_name'] + '_' + datetime.now().strftime('%Y%m%d_%H%M%S')
    destination = root / stem
    while destination.exists():
        destination = root / (stem + '_' + uuid.uuid4().hex[:6])
    try:
        release_dir.rename(destination)
    except OSError as exc:
        # Windows raises WinError 17 for H: -> C: moves (Linux errno.EXDEV).
        # Copy into a hidden sibling folder ON THE DESTINATION VOLUME, then
        # rename within that volume only after every byte has been copied.
        # Never publish a partial game or touch earlier successful releases.
        if exc.errno != errno.EXDEV and getattr(exc, 'winerror', None) != 17:
            raise
        pending = root / ('.pending_' + uuid.uuid4().hex)
        try:
            shutil.copytree(release_dir, pending)
            pending.rename(destination)
        finally:
            if pending.exists():
                shutil.rmtree(pending, ignore_errors=True)
        shutil.rmtree(release_dir, ignore_errors=True)
    return destination


def write_game_integrity_manifest(release: Path, manifest: dict) -> Path:
    """Create a full release SHA-256 inventory before promoting a tested EXE.

    Integrity is not a code-signature or proof that GPU rendering succeeded.
    No files of an earlier release are changed.
    """
    output=release/'GAME_FILES_SHA256.json'
    if not release.is_dir() or output.exists():
        raise ExportError('Staged game missing or release manifest already exists')
    items={}
    for filename in sorted(release.rglob('*')):
        if filename.is_symlink():
            raise ExportError('Symlink inside Windows game output is not allowed')
        if filename.is_file():
            rel=filename.relative_to(release).as_posix()
            items[rel]=hashlib.sha256(filename.read_bytes()).hexdigest()
    if not items or not any(name.endswith('.exe') for name in items):
        raise ExportError('Missing compiled game files')
    record={'format':'BCT-WINDOWS-FILES-SHA256-1',
            'game_exe':checked_exe_name(manifest['exe_name'])+'.exe',
            'source_version':'0.17.11.2', 'files':items}
    output.write_text(json.dumps(record,indent=2,ensure_ascii=False),encoding='utf-8')
    verify_game_integrity_manifest(release)
    return output


def verify_game_integrity_manifest(release: Path) -> int:
    path=release/'GAME_FILES_SHA256.json'
    record=json.loads(path.read_text(encoding='utf-8'))
    if type(record) is not dict or record.get('format')!='BCT-WINDOWS-FILES-SHA256-1':
        raise ExportError('Invalid game file manifest')
    listing=record.get('files')
    if type(listing) is not dict or not listing:
        raise ExportError('Empty game file manifest')
    expected={x.relative_to(release).as_posix() for x in release.rglob('*') if x.is_file()}
    if expected-set([path.name]) != set(listing):
        raise ExportError('Game release content mismatch')
    for relative,digest in listing.items():
        if type(relative) is not str or type(digest) is not str or len(digest)!=64 or not all(c in '0123456789abcdef' for c in digest):
            raise ExportError('Invalid hash record')
        target=release/relative
        if target.is_symlink() or not target.resolve().is_relative_to(release.resolve()) or not target.is_file():
            raise ExportError('Invalid packaged file: '+relative)
        if hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
            raise ExportError('Windows game file hash mismatch: '+relative)
    return len(listing)


def run_export(request_path: Path, log, python: Path, execute) -> Path:
    """Build for Windows. *execute* is the existing logged subprocess runner."""
    request = ExportRequest.from_json(request_path)
    validate_request(request)  # No overwrites or input deletion on validation failure.
    workroot = ROOT / 'build' / 'game_exports' / uuid.uuid4().hex
    stage = workroot / 'payload'
    build_dir = workroot / 'pyinstaller'
    try:
        manifest = stage_resources(request, stage)
        execute(log, 'Compiling independent Windows game (no editor entrypoint)',
                game_builder_args(python, request, stage, build_dir))
        release = build_dir / 'dist' / request.exe_name
        verify_staged_game(release, manifest)
        for level in manifest['levels']:
            report = workroot / ('gpu_' + level + '.txt')
            report.parent.mkdir(parents=True, exist_ok=True)
            cmd = [str(release / (request.exe_name + '.exe')), '--smoke-test', '--level', level,
                   '--smoke-report', str(report)]
            execute(log, 'Live GPU standalone game smoke: ' + level, cmd)
            if not report.is_file() or report.read_text(encoding='utf-8').strip() != 'STANDALONE_GPU_PASS':
                raise ExportError('Game smoke report missing or failed for ' + level)
        # Only hash the complete, GPU-smoke-approved output. Then publish atomically.
        write_game_integrity_manifest(release, manifest)
        published = publish_game(release, manifest)
        log.write('\nGAME EXPORTED: ' + str(published) + '\n')
        log.flush()
        print('[SUCCESS] Game ready: ' + str(published / (request.exe_name + '.exe')), flush=True)
        return published
    finally:
        # Leave user data untouched; remove only this invocation's unique work dir.
        shutil.rmtree(workroot, ignore_errors=True)
