"""0.3 visual environment roundtrips, editor integration and release safety."""
from pathlib import Path
import tempfile
import unittest
from editor.model import LevelDocument
from game.core.resources import read_level
from game.core.state import ArenaSpec, Match
from game.territory.themes import THEMES, get_theme
from tools import windows_builder as build

ROOT=Path(__file__).resolve().parents[1]

class VisualThemeTests(unittest.TestCase):
    def test_both_environment_presets_are_present(self):
        self.assertEqual(set(THEMES), {'sky_island','neon_city','prism_garden'})
        for key in THEMES:
            env=get_theme(key)
            self.assertEqual(len(env.sky),5)
            for color in env.sky:
                self.assertEqual(len(color),3)
                self.assertTrue(all(0<=v<=1 for v in color))

    def test_invalid_theme_rejected_before_launch(self):
        with self.assertRaisesRegex(ValueError,'Unknown Color Territory environment'):
            ArenaSpec.from_dict({'theme':'anything_else'})
        with self.assertRaises(ValueError):
            LevelDocument.blank().update_properties(theme='anything_else')

    def test_theme_saved_and_reloadable_by_match_and_game(self):
        doc=LevelDocument.blank()
        self.assertTrue(doc.update_properties(theme='neon_city'))
        with tempfile.TemporaryDirectory() as directory:
            path=doc.save(Path(directory)/'neon_demo.json')
            self.assertEqual(LevelDocument.load(path).data['theme'],'neon_city')
            spec=read_level(str(path))
            self.assertEqual(spec.theme,'neon_city')
            self.assertEqual(Match(spec).spec.theme,'neon_city')

    def test_demo_levels_pass_rules_and_have_distinct_themes(self):
        one=read_level('island01.json')
        two=read_level('neon_city.json')
        self.assertEqual(one.theme,'sky_island')
        self.assertEqual(two.theme,'neon_city')
        self.assertEqual(Match(two).playable_tiles, two.width*two.height-len(two.blocked))

    def test_undo_redo_restores_theme(self):
        doc=LevelDocument.blank()
        doc.update_properties(theme='neon_city')
        self.assertTrue(doc.undo())
        self.assertEqual(doc.data['theme'],'sky_island')
        self.assertTrue(doc.redo())
        self.assertEqual(doc.data['theme'],'neon_city')

    def test_neon_map_is_required_for_windows_release(self):
        self.assertTrue((ROOT/'levels/neon_city.json').is_file())
        import inspect
        source=inspect.getsource(build.main)
        self.assertIn('smoke_test_staged_exe(log)',source)
        self.assertIn('smoke_test_second_theme(log)',inspect.getsource(build.smoke_test_staged_exe))
        self.assertIn('neon_city.json',inspect.getsource(build.verify_staged_assets))
        self.assertLess(source.index('smoke_test_staged_exe(log)'),source.index('transaction(log)'))

    def test_editor_selection_is_saved_in_canonical_json(self):
        src=(ROOT/'editor/studio.py').read_text(encoding='utf-8')
        self.assertIn('ttk.Combobox',src)
        self.assertIn("self.doc.update_properties(theme=key)",src)
        self.assertIn("self._sync_theme()",src)
        self.assertIn("0.7.0",src)

    def test_panda_theme_and_effects_are_reachable_in_runtime(self):
        root=(ROOT/'game')
        arena=(root/'territory/arena.py').read_text(encoding='utf-8')
        env=(root/'territory/environment.py').read_text(encoding='utf-8')
        effects=(root/'effects/paint.py').read_text(encoding='utf-8')
        app=(root/'app.py').read_text(encoding='utf-8')
        self.assertIn('self.environment=Environment(self)',arena)
        self.assertIn('self.environment.update(dt)',arena)
        self.assertIn('sky_gradient',env)
        self.assertIn("kind=='portal'",env)
        self.assertIn('self.shockwaves',effects)
        self.assertIn('high_quality',env)
        self.assertIn('self.particles.trail(',app)

    def test_graphics_quality_has_safe_default(self):
        import json
        cfg=json.loads((ROOT/'config/game.json').read_text(encoding='utf-8'))
        self.assertEqual(cfg['graphics_quality'],'balanced')
        env=(ROOT/'game/territory/environment.py').read_text(encoding='utf-8')
        self.assertIn("(quality=='high')",env)
        self.assertIn('if self.high_quality else',env)

    def test_hud_uses_viewport_safe_positions(self):
        interface=(ROOT/'game/ui/interface.py').read_text(encoding='utf-8')
        self.assertIn('hud_x=min(1.16',interface)
        self.assertIn('pos=(-hud_x,.816)',interface)
        self.assertIn('pos=(hud_x,.816)',interface)
        self.assertIn('self.power_panel=DirectFrame',interface)

    def test_roadmap_is_game_specific_and_updated(self):
        roadmap=(ROOT/'doc/ROADMAP_FA.md').read_text(encoding='utf-8')
        self.assertIn('0.4.0',roadmap)
        self.assertIn('0.4',roadmap)
        self.assertIn('0.5',roadmap)
        self.assertIn('LAN',roadmap)
        self.assertIn('ویرایشگر اختصاصی',roadmap)
        self.assertNotIn('باقی‌ماندهٔ ضروری برای تبدیل شدن به انجین عمومی',roadmap)

    def test_source_launchers_do_not_start_stale_exe(self):
        for filename in ('RUN_EDITOR.bat','RUN_GAME.bat'):
            bat=(ROOT/filename).read_text(encoding='utf-8')
            self.assertIn(r'".venv\Scripts\python.exe" "main.py"',bat)
            self.assertNotIn('latest_release.txt', '\n'.join(line for line in bat.splitlines() if not line.lower().startswith('rem ')))
            self.assertIn('0.17.11.2',bat)

    def test_previous_scoring_and_two_player_controls_preserved(self):
        match=Match(read_level('neon_city.json'))
        self.assertEqual(len(match.runners),2)
        self.assertEqual(match.score,{1:1,2:1})
        self.assertEqual(match.spec.player_speed,6.2)

if __name__=='__main__': unittest.main()
