"""Windows export regression: UTF-8 pipes, legacy CP1252 consoles and HUD tests."""
from __future__ import annotations
import os
from pathlib import Path
import subprocess
import sys
import unittest

from tools import windows_builder

ROOT=Path(__file__).resolve().parents[1]


class WindowsExportUnicodeTests(unittest.TestCase):
    def test_builder_sets_utf8_for_children(self):
        env=windows_builder.utf8_subprocess_env()
        self.assertEqual(env['PYTHONIOENCODING'],'utf-8:backslashreplace')
        self.assertEqual(env['PYTHONUTF8'],'1')
        src=(ROOT/'tools/windows_builder.py').read_text(encoding='utf-8')
        self.assertIn('env=utf8_subprocess_env()',src)
        bat=(ROOT/'BUILD_WINDOWS.bat').read_text(encoding='utf-8')
        self.assertIn('set "PYTHONIOENCODING=utf-8:backslashreplace"',bat)
        self.assertIn('set "PYTHONUTF8=1"',bat)

    def test_legacy_charmap_console_can_print_replacement_char(self):
        # Previously this exact U+FFFD output crashed the build reporter.
        command=("import sys;from tools.windows_builder import configure_console_utf8;"
                 "configure_console_utf8();print('decode error: '+chr(65533),flush=True)")
        env=os.environ.copy()
        env['PYTHONIOENCODING']='cp1252:strict'
        env.pop('PYTHONUTF8',None)
        proc=subprocess.run([sys.executable,'-c',command],cwd=ROOT,env=env,
                            stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20)
        self.assertEqual(proc.returncode,0,proc.stderr.decode('utf-8',errors='replace'))
        self.assertIn('\ufffd',proc.stdout.decode('utf-8'))

    def test_error_log_path_is_export_specific(self):
        bat=(ROOT/'BUILD_WINDOWS.bat').read_text(encoding='utf-8')
        self.assertIn('if "%~1"=="--export-game-config"',bat)
        self.assertIn('echo Read: "%cd%\\build\\game_export.log"',bat)
        self.assertIn('echo Read: "%cd%\\build\\windows_build.log"',bat)

    def test_source_has_current_categorized_hud_assertions(self):
        src=(ROOT/'game/ui/interface.py').read_text('utf8')
        tests=(ROOT/'tests/test_cinematic_vfx_0175.py').read_text('utf8')
        self.assertIn('layout_for(self.aspect,len(teams)==2)',src)
        self.assertIn("self.select_power_category(self.power_category)",src)
        self.assertIn("self.assertIn('layout_for(self.aspect,len(teams)==2)',src)",tests)
        self.assertNotIn("self.assertIn('icon_half=min(.093 if single_row else .077,spacing*.49)',src)",tests)


if __name__=='__main__':
    unittest.main()
