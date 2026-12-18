"""Portable checks for Windows packaging command and safety invariants."""
import unittest
from pathlib import Path
import os
from tools.windows_builder import (builder_args, expected_python_version, EXE_NAME, LIVE, STAGED, BACKUP,
                                   ROOT, SPEC_DIR, BUILD_VERSION, check_packaging_inputs)


class WindowsBuilderTests(unittest.TestCase):
    def test_packaging_includes_all_required_data(self):
        cmd = builder_args(Path('python.exe'))
        self.assertIn('--windowed', cmd)
        self.assertIn('--onedir', cmd)
        self.assertIn('--collect-all', cmd)
        self.assertIn('panda3d', cmd)
        self.assertIn('PIL.JpegImagePlugin', cmd)
        self.assertIn('PIL.PngImagePlugin', cmd)
        for name in ('assets', 'levels', 'config'):
            self.assertIn(f'{__import__("os").pathsep}{name}', ' '.join(cmd))

    def test_spec_file_uses_project_root_to_resolve_resources(self):
        """Regression: old build/spec caused PyInstaller to seek build/spec/assets."""
        cmd = builder_args(Path('python.exe'))
        specdir = Path(cmd[cmd.index('--specpath') + 1])
        self.assertEqual(specdir.resolve(), ROOT.resolve())
        self.assertEqual(SPEC_DIR.resolve(), ROOT.resolve())
        for resource_name in ('assets', 'levels', 'config'):
            self.assertTrue((specdir / resource_name).is_dir())
            self.assertFalse((ROOT / 'build' / 'spec' / resource_name).is_dir())
        for i, arg in enumerate(cmd):
            if arg == '--add-data':
                source, target = cmd[i+1].split(os.pathsep, maxsplit=1)
                self.assertTrue(Path(source).is_dir())
                self.assertEqual((specdir / target).resolve(), Path(source).resolve())

    def test_preflight_build_resources(self):
        check_packaging_inputs()
        self.assertEqual(BUILD_VERSION, '0.17.11.1')

    def test_windows_batch_python_probe_is_parseable_and_uses_no_cmd_caret(self):
        """Regression: 0.1.2 used ^> inside Python -c and rejected installed Python."""
        import ast
        bat = (ROOT / 'BUILD_WINDOWS.bat').read_text(encoding='utf-8')
        probe_lines = [line for line in bat.splitlines()
                       if line.startswith('set "BEHZAD_PY_PROBE=')]
        self.assertEqual(len(probe_lines), 1)
        probe = probe_lines[0].removeprefix('set "BEHZAD_PY_PROBE=').removesuffix('"')
        ast.parse(probe)
        self.assertIn("struct.calcsize('P') == 8", probe)
        self.assertIn('sys.version_info[:2] == (3,12)', probe)
        self.assertNotIn('^>', bat)
        self.assertNotIn('sys.maxsize', bat)
        self.assertIn(r'if not exist "%~dp0.venv\Scripts\python.exe" goto :try_launcher', bat)

    def test_source_runner_reuses_proven_python_detection(self):
        bat = (ROOT / 'RUN_SOURCE.bat').read_text(encoding='utf-8')
        self.assertIn('call "BUILD_WINDOWS.bat" --source-only', bat)
        self.assertNotIn('py -3.12 -c', bat)

    def test_py_still_builds_using_absolute_resource_paths(self):
        bat = (ROOT / 'BUILD_WINDOWS.bat').read_text(encoding='utf-8')
        self.assertIn(r'"tools\windows_builder.py" %*', bat)
        self.assertIn('py -3.12 -c "%BEHZAD_PY_PROBE%"', bat)
        cmd = builder_args(Path('python.exe'))
        self.assertEqual(Path(cmd[cmd.index('--specpath') + 1]), ROOT)

    def test_staged_exe_requires_live_graphics_verification(self):
        import inspect
        import tools.windows_builder as builder
        source = inspect.getsource(builder.main)
        self.assertIn('smoke_test_staged_exe(log)', source)
        self.assertLess(source.index('smoke_test_staged_exe(log)'),
                        source.index('transaction(log)'))

    def test_required_pillow_is_installed_for_runtime(self):
        requirements = (ROOT / 'requirements-runtime.txt').read_text(encoding='utf-8')
        self.assertIn('Pillow', requirements)

    def test_release_paths_do_not_alias_each_other(self):
        self.assertNotEqual(LIVE, STAGED)
        self.assertNotEqual(LIVE, BACKUP)
        self.assertEqual(EXE_NAME, 'BehzadColorStudio.exe')

    def test_python_requirement_is_explicit(self):
        self.assertIn('3.12', expected_python_version())
        self.assertIn('64-bit', expected_python_version())


if __name__ == '__main__':
    unittest.main()
