"""Static safety checks for the opt-in legacy audio-process recovery tool."""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]

class LegacyCleanupTests(unittest.TestCase):
    def test_cleanup_only_matches_project_directory_and_game_switch(self):
        ps=(ROOT/'tools/stop_orphaned_game_audio.ps1').read_text(encoding='utf-8')
        self.assertIn('$project',ps)
        self.assertIn('Get-CimInstance',ps)
        self.assertIn('--game',ps)
        self.assertIn('BehzadColorTerritory.exe',ps)
        self.assertIn('Stop-Process -Id $proc.ProcessId',ps)
        self.assertNotIn('taskkill /IM python',ps)

    def test_cleanup_is_opt_in(self):
        bat=(ROOT/'STOP_ORPHANED_GAME_AUDIO.bat').read_text(encoding='utf-8')
        self.assertIn('stop_orphaned_game_audio.ps1',bat)
        for launch in ('START_HERE.bat','RUN_EDITOR.bat','RUN_GAME.bat'):
            self.assertNotIn('STOP_ORPHANED_GAME_AUDIO', (ROOT/launch).read_text(encoding='utf-8'))
