"""Verify and repair the game runtime used by the *current* Python process.

The editor/game source launchers historically reused an old .venv and skipped
installing new dependencies, so the UI opened but launching Player.glb failed
with ``ModuleNotFoundError: No module named 'gltf'``.  This script is
standard-library-only and is safe to execute before importing Panda3D.

Frozen PyInstaller EXEs must never run pip: the release builder is responsible
for including and smoke-testing the GLB loader inside the packaged executable.
"""
from __future__ import annotations

import argparse
import importlib
import importlib.metadata
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = ROOT / 'requirements-runtime.txt'
LOG = ROOT / 'build' / 'runtime_dependencies.log'

# Distribution name, Python module, expected pinned version (None: compatible range).
REQUIRED = (
    ('panda3d', 'panda3d.core', '1.10.16'),
    ('panda3d-gltf', 'gltf', '1.3.0'),
    ('panda3d-simplepbr', 'simplepbr', '0.13.1'),
    ('Pillow', 'PIL.Image', None),
)


class RuntimeDependencyError(RuntimeError):
    pass


def missing_runtime() -> list[str]:
    """Describe missing or unusable packages, not merely their filenames."""
    problems = []
    for distribution, module, pinned in REQUIRED:
        try:
            version = importlib.metadata.version(distribution)
            if pinned is not None and version != pinned:
                problems.append(f'{distribution} {version} (requires {pinned})')
                continue
            if distribution == 'Pillow':
                major, minor = (int(value) for value in version.split('.')[:2])
                if (major, minor) < (10, 4) or major >= 12:
                    problems.append(f'Pillow {version} (requires >=10.4,<12)')
                    continue
            importlib.import_module(module)
        except importlib.metadata.PackageNotFoundError:
            problems.append(f'{distribution} ({module}) is not installed')
        except (ImportError, RuntimeError, OSError, ValueError, TypeError) as exc:
            problems.append(f'{distribution} ({module}): {type(exc).__name__}: {exc}')
    return problems


def ensure_runtime(*, install: bool = True) -> None:
    """Install only when imports/versions are invalid, then verify all imports."""
    problems = missing_runtime()
    if not problems:
        return
    if not install:
        raise RuntimeDependencyError('Runtime libraries missing:\n- ' + '\n- '.join(problems))
    if getattr(sys, 'frozen', False):
        raise RuntimeDependencyError(
            'The EXE is missing bundled runtime modules. Rebuild the release; do not install pip packages into an EXE.')
    if not REQUIREMENTS.is_file():
        raise RuntimeDependencyError(f'Missing dependency manifest: {REQUIREMENTS}')
    LOG.parent.mkdir(parents=True, exist_ok=True)
    print('[BEHZAD] Repairing runtime libraries in the current Python environment:', sys.executable, flush=True)
    print('\n'.join(' - ' + issue for issue in problems), flush=True)
    with LOG.open('w', encoding='utf-8') as log:
        log.write('Python: ' + sys.executable + '\nMissing:\n- ' + '\n- '.join(problems) + '\n')
        commands = ([sys.executable, '-m', 'pip', '--version'],)
        try:
            # A previous interrupted installation may have left this venv without pip.
            pip = subprocess.run(commands[0], cwd=ROOT, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                                 errors='replace', timeout=30)
            log.write('pip probe: ' + pip.stdout + '\n')
            if pip.returncode != 0:
                rescue = subprocess.run([sys.executable, '-m', 'ensurepip', '--upgrade'],
                                        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, encoding='utf-8', errors='replace', timeout=90)
                log.write('ensurepip: ' + rescue.stdout + '\n')
                if rescue.returncode:
                    raise RuntimeDependencyError('pip repair failed; inspect ' + str(LOG))
            command = [sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check',
                       '--prefer-binary', '--only-binary=:all:', '-r', str(REQUIREMENTS)]
            log.write('Installing: ' + subprocess.list2cmdline(command) + '\n')
            result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True,
                                    encoding='utf-8', errors='replace', timeout=300)
            log.write(result.stdout + '\n')
            if result.returncode:
                raise RuntimeDependencyError(
                    f'Dependency installation failed (pip exit {result.returncode}). '
                    f'Check Internet access and {LOG}. You may run:\n'
                    f'"{sys.executable}" -m pip install -r "{REQUIREMENTS}"')
        except (OSError, subprocess.TimeoutExpired) as exc:
            log.write(f'Failure: {type(exc).__name__}: {exc}\n')
            raise RuntimeDependencyError(f'Cannot repair runtime dependencies: {exc}. See {LOG}') from exc
    importlib.invalidate_caches()
    still_missing = missing_runtime()
    if still_missing:
        raise RuntimeDependencyError('Dependencies still unavailable after installation:\n- '
                                     + '\n- '.join(still_missing) + '\nFull log: ' + str(LOG))
    print('[BEHZAD] GLB loader, PBR, Panda3D and Pillow verified in the active Python.', flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true', help='Report missing packages without attempting installation')
    args = parser.parse_args(argv)
    try:
        ensure_runtime(install=not args.check)
        print('[BEHZAD] Runtime dependencies ready.')
        return 0
    except RuntimeDependencyError as exc:
        print('[BEHZAD] Runtime dependency failure:\n' + str(exc), file=sys.stderr)
        return 12


if __name__ == '__main__':
    raise SystemExit(main())
