"""Editor/save/project tests independent of a display server or Panda3D."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from editor.model import LevelDocument, safe_project_name
from game.core.state import ArenaSpec, Match
from game.core.resources import read_level
from tools import windows_builder as build


class StudioModelTests(unittest.TestCase):
    def test_blank_level_is_valid(self):
        doc=LevelDocument.blank()
        self.assertTrue(doc.validate())
        self.assertEqual(len(doc.data['spawns']),2)

    def test_editor_paint_persists_into_game_rules(self):
        doc=LevelDocument.blank()
        doc.paint(4,3,'block')
        doc.paint(3,3,'crystal')
        doc.paint(2,2,'spawn_blue')
        with tempfile.TemporaryDirectory() as temp:
            path=doc.save(Path(temp)/'map.json')
            loaded=LevelDocument.load(path)
            self.assertIn([4,3],loaded.data['blocked'])
            spec=read_level(str(path))
            self.assertIn((4,3),spec.blocked)
            self.assertIn((3,3,'crystal'),spec.objects)
            game=Match(spec)
            self.assertEqual(game.spec.spawns[0],(2,2))

    def test_editor_does_not_allow_blocked_player_spawn(self):
        doc=LevelDocument.blank()
        with self.assertRaises(ValueError):
            doc.paint(*doc.data['spawns'][0],'block')
        doc.paint(5,2,'block')
        with self.assertRaises(ValueError):
            doc.paint(5,2,'spawn_blue')

    def test_undo_redo_and_property_update(self):
        doc=LevelDocument.blank()
        doc.paint(2,2,'column')
        doc.undo()
        self.assertFalse(doc.data['objects'])
        doc.redo()
        self.assertEqual(doc.data['objects'][0]['kind'],'column')
        doc.update_properties(width=12,height=8,title='نمونه')
        self.assertEqual(doc.data['width'],12)
        self.assertTrue(doc.validate())

    def test_duplicate_objects_invalid(self):
        doc=LevelDocument.blank()
        doc.data['objects']=[{'x':3,'y':3,'kind':'crate'}]*2
        with self.assertRaises(ValueError):doc.validate()

    def test_save_is_atomic_and_reloadable(self):
        with tempfile.TemporaryDirectory() as temp:
            doc=LevelDocument.blank()
            path=doc.save(Path(temp)/'map.json')
            self.assertFalse(doc.dirty)
            self.assertEqual(LevelDocument.load(path).data,doc.data)
            self.assertFalse(path.with_suffix('.json.tmp').exists())

    def test_safe_project_name(self):
        self.assertEqual(safe_project_name('Map A #1'), 'Map_A__1')
        with self.assertRaises(ValueError): safe_project_name('////')

    def test_release_promotion_never_renames_locked_old_game(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            staged=folder/'build'/'_release'/'BehzadColorStudio'
            staged.mkdir(parents=True)
            (staged/'BehzadColorStudio.exe').write_text('dummy',encoding='ascii')
            old=folder/'dist'/'BehzadColorTerritory'
            old.mkdir(parents=True)
            (old/'locked.exe').write_bytes(b'old')
            latest=folder/'dist'/'latest_release.txt'
            import io
            with (patch.object(build,'ROOT',folder),
                  patch.object(build,'STAGED',staged),
                  patch.object(build,'LATEST_POINTER',latest),
                  patch.object(build,'verify_staged_assets',lambda:None)):
                result=build.transaction(io.StringIO())
            self.assertTrue((old/'locked.exe').exists())
            self.assertTrue((result/'BehzadColorStudio.exe').exists())
            self.assertEqual(latest.read_text(encoding='utf-8').strip(),result.name)
            self.assertNotEqual(old,result)

    def test_editor_smoke_is_called_before_publish(self):
        import inspect
        source=inspect.getsource(build.main)
        self.assertLess(source.index('smoke_test_editor(log)'),source.index('transaction(log)'))

    def test_audio_uses_os_safe_panda_filenames(self):
        source=(Path(__file__).resolve().parents[1]/'game'/'app.py').read_text(encoding='utf-8')
        self.assertIn('Filename.fromOsSpecific',source)

    def test_default_main_launches_editor(self):
        text=(Path(__file__).resolve().parents[1]/'main.py').read_text(encoding='utf-8')
        self.assertIn('from editor.studio import main as studio_main',text)
        self.assertIn("parser.add_argument('--game'",text)

if __name__=='__main__': unittest.main()
