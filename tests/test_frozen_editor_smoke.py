"""Regression tests for PyInstaller --windowed editor startup.

A frozen EXE does not necessarily contain inspectable source files or a
usable stdout pipe.  The editor validation must be runtime-only and must
communicate its result through a fresh report file.
"""
from __future__ import annotations

import ast
from contextlib import redirect_stderr
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import main as game_entry
from tools import windows_builder as builder


class DummyRoot:
    def withdraw(self): pass
    def update_idletasks(self): pass
    def destroy(self): pass


class DummyImage:
    def width(self): return 134
    def height(self): return 28


class DummyStudio:
    def __init__(self, root):
        self.canvas = object()
        self.fields = {'title': object()}
        self.project_list = object()

    def _rtl_icon(self, text, bg, fg, size=14, bold=False):
        assert 'آزمایش' in text
        return DummyImage()


class FrozenEditorRegressionTests(unittest.TestCase):
    def test_main_runtime_has_no_getsource_calls(self):
        tree = ast.parse(Path(game_entry.__file__).read_text(encoding='utf-8'))
        getsource_calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
                           and isinstance(n.func, ast.Attribute) and n.func.attr == 'getsource']
        self.assertEqual(getsource_calls, [])

    def test_editor_smoke_works_without_source_or_stdout(self):
        import inspect
        import tkinter as tk
        from editor import studio
        with tempfile.TemporaryDirectory() as temp:
            report = Path(temp) / 'editor_report.txt'
            with (patch.object(inspect, 'getsource', side_effect=OSError('no source code in frozen EXE')),
                  patch.object(tk, 'Tk', DummyRoot),
                  patch.object(studio, 'Studio', DummyStudio),
                  patch.object(sys, 'stdout', None)):
                result = game_entry.main(['--editor-smoke', '--editor-smoke-report', str(report)])
            self.assertEqual(result, 0)
            self.assertEqual(report.read_text(encoding='ascii').splitlines(),
                             ['RTL_BASIC_PASS', 'RTL_RENDER_PASS', 'EDITOR_SMOKE_PASS'])

    def test_normal_editor_error_is_logged_with_no_console(self):
        from editor import studio
        with tempfile.TemporaryDirectory() as temp:
            with (patch.object(studio, 'main', side_effect=RuntimeError('simulated startup failure')),
                  patch.object(Path, 'home', return_value=Path(temp)),
                  patch.object(sys, 'stdout', None),
                  patch.object(sys, 'stderr', None)):
                result = game_entry.main([])
            self.assertEqual(result, 1)
            error_log = Path(temp) / 'BehzadColorStudio' / 'editor_error.log'
            self.assertIn('simulated startup failure', error_log.read_text(encoding='utf-8'))

    def test_builder_uses_report_even_when_exe_stdout_is_empty(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            expected_report = root / 'build' / '_staged_editor_smoke_report.txt'
            def fake_run(cmd, **kwargs):
                self.assertEqual(cmd[-2], '--editor-smoke-report')
                self.assertEqual(Path(cmd[-1]), expected_report)
                expected_report.parent.mkdir(parents=True, exist_ok=True)
                expected_report.write_text('RTL_BASIC_PASS\nRTL_RENDER_PASS\nEDITOR_SMOKE_PASS\n',
                                           encoding='ascii')
                return __import__('subprocess').CompletedProcess(cmd, 0, '', '')
            with (patch.object(builder, 'ROOT', root),
                  patch.object(builder, 'STAGED', root / 'staged'),
                  patch.object(builder.subprocess, 'run', side_effect=fake_run)):
                builder.smoke_test_editor(io.StringIO())

    def test_builder_rejects_missing_report_despite_zero_exit_status(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with (patch.object(builder, 'ROOT', root),
                  patch.object(builder, 'STAGED', root / 'staged'),
                  patch.object(builder.subprocess, 'run', return_value=__import__('subprocess').CompletedProcess([], 0, '', ''))):
                with self.assertRaises(builder.BuildError):
                    builder.smoke_test_editor(io.StringIO())


if __name__ == '__main__':
    unittest.main()
