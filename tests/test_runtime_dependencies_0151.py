"""0.15.2: regression for GLB loader missing from an old Windows venv.

Run without Panda3D installed; do not change the machine's Python environment.
"""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import importlib.metadata
import tempfile

from tools import runtime_preflight as dep
from tools import windows_builder as build

ROOT = Path(__file__).resolve().parents[1]


class RuntimePreflightTests(TestCase):
    def test_runtime_manifest_lists_actual_glb_and_pbr_requirements(self):
        manifest = (ROOT / 'requirements-runtime.txt').read_text(encoding='utf-8')
        self.assertIn('panda3d-gltf==1.3.0', manifest)
        self.assertIn('panda3d-simplepbr==0.13.1', manifest)
        self.assertIn('panda3d==1.10.16', manifest)

    def test_missing_glb_loader_detected_by_import_not_just_package_metadata(self):
        def package_version(name):
            return {'panda3d': '1.10.16', 'panda3d-gltf': '1.3.0',
                    'panda3d-simplepbr': '0.13.1', 'Pillow': '11.3.0'}[name]

        def load(name):
            if name == 'gltf':
                raise ModuleNotFoundError("No module named 'gltf'")
            return SimpleNamespace()

        with patch.object(dep.importlib.metadata, 'version', side_effect=package_version), \
             patch.object(dep.importlib, 'import_module', side_effect=load):
            problems = dep.missing_runtime()
        self.assertEqual(len(problems), 1)
        self.assertIn('panda3d-gltf', problems[0])
        self.assertIn('gltf', problems[0])

    def test_no_install_mode_fails_before_pip(self):
        with patch.object(dep, 'missing_runtime', return_value=['panda3d-gltf missing']), \
             patch.object(dep.subprocess, 'run') as runner:
            with self.assertRaisesRegex(dep.RuntimeDependencyError, 'panda3d-gltf'):
                dep.ensure_runtime(install=False)
            runner.assert_not_called()

    def test_healthy_venv_skips_pip_entirely(self):
        with patch.object(dep, 'missing_runtime', return_value=[]), \
             patch.object(dep.subprocess, 'run') as runner:
            dep.ensure_runtime()
            runner.assert_not_called()

    def test_missing_import_is_installed_into_running_interpreter(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            manifest = root / 'requirements-runtime.txt'
            manifest.write_text('panda3d-gltf==1.3.0\n', encoding='utf-8')
            results = [SimpleNamespace(returncode=0, stdout='pip ready'),
                       SimpleNamespace(returncode=0, stdout='Successfully installed panda3d-gltf')]
            with patch.object(dep, 'ROOT', root), \
                 patch.object(dep, 'REQUIREMENTS', manifest), \
                 patch.object(dep, 'LOG', root/'build/runtime_dependencies.log'), \
                 patch.object(dep, 'missing_runtime', side_effect=[['gltf missing'], []]), \
                 patch.object(dep.subprocess, 'run', side_effect=results) as runner:
                dep.ensure_runtime()
            arguments = runner.call_args_list[1].args[0]
            self.assertEqual(arguments[:4], [dep.sys.executable, '-m', 'pip', 'install'])
            self.assertEqual(arguments[-2:], ['-r', str(manifest)])
            log = (root/'build/runtime_dependencies.log').read_text(encoding='utf-8')
            self.assertIn('Successfully installed panda3d-gltf', log)
            self.assertIn(dep.sys.executable, log)

    def test_frozen_application_never_attempts_pip_repair(self):
        with patch.object(dep, 'missing_runtime', return_value=['gltf missing']), \
             patch.object(dep.sys, 'frozen', True, create=True), \
             patch.object(dep.subprocess, 'run') as runner:
            with self.assertRaisesRegex(dep.RuntimeDependencyError, 'EXE'):
                dep.ensure_runtime()
            runner.assert_not_called()

    def test_all_three_source_bats_check_dependencies_before_startup(self):
        for filename in ('RUN_EDITOR.bat', 'RUN_GAME.bat', 'RUN_3D_EDITOR.bat'):
            with self.subTest(filename=filename):
                batch = (ROOT/filename).read_text(encoding='utf-8')
                self.assertIn('tools\\runtime_preflight.py', batch)
                self.assertLess(batch.index('tools\\runtime_preflight.py'), batch.index('main.py'))
        main = (ROOT/'main.py').read_text(encoding='utf-8')
        self.assertIn('ensure_runtime(install=True)', main)
        self.assertIn("not getattr(sys, 'frozen', False)", main)

    def test_frozen_exe_bundles_gltf_and_pbr_and_checks_each_map(self):
        args = build.builder_args(ROOT/'.venv/Scripts/python.exe')
        self.assertIn('gltf', args)
        self.assertIn('simplepbr', args)
        self.assertIn('--collect-all', args)
        source = (ROOT/'tools/windows_builder.py').read_text(encoding='utf-8')
        self.assertIn('smoke_test_every_map(log)', source)
        self.assertIn('import gltf; import simplepbr', source)

    def test_release_number_is_consistent(self):
        self.assertEqual(build.BUILD_VERSION, '0.17.11.1')
