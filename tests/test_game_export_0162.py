"""Standalone game exporter regression tests; no Windows/GPU test is faked."""
from __future__ import annotations
import errno
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from editor.model import LevelDocument
from game.core.resources import read_level
from tools import game_export as e
import release_game


class GameExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.first = e.ROOT / 'levels' / 'island01.json'
        self.second = e.ROOT / 'levels' / 'terrain_showcase.json'
        self.request = e.ExportRequest('جنگ قلمرو رنگی بهزاد', 'MyColorGame',
                    (self.first, self.second), modes=('solo_ai','lan'))

    def test_validates_real_maps_and_modes(self):
        accepted = e.validate_request(self.request)
        self.assertEqual([p.name for p, _ in accepted], ['island01.json','terrain_showcase.json'])
        self.assertEqual(self.request.modes, ('solo_ai','lan'))

    def test_prevents_malicious_and_reserved_names(self):
        for name in ('../game','Game Name','Game.exe','1Game','CON','COM1','', 'G'*49):
            with self.subTest(name=name), self.assertRaises(e.ExportError):
                e.checked_exe_name(name)
        self.assertEqual(e.checked_exe_name('My_Color-Game2'), 'My_Color-Game2')

    def test_rejects_empty_invalid_or_duplicate_modes(self):
        for modes in ((), ('bad',), ('lan','lan')):
            with self.subTest(modes=modes), self.assertRaises(e.ExportError):
                e.validate_request(e.ExportRequest('title','Valid',(self.first,), modes=modes))

    def test_rejects_duplicated_map_filenames_even_different_paths(self):
        clone = self.folder / 'island01.json'
        shutil.copyfile(self.first, clone)
        with self.assertRaisesRegex(e.ExportError, 'same filename'):
            e.validate_request(e.ExportRequest('title','Valid',(self.first,clone)))

    def test_rejects_invalid_map_without_altering_original(self):
        bad = self.folder / 'bad.json'
        bad.write_text('{"oops": 12}',encoding='utf-8')
        with self.assertRaises((ValueError,KeyError,TypeError)):
            e.validate_request(e.ExportRequest('title','Valid',(bad,)))
        self.assertEqual(json.loads(bad.read_text(encoding='utf-8')), {'oops':12})

    def test_stage_only_selected_maps_without_modifying_editor_assets(self):
        old_hash = hashlib.sha256((e.ROOT/'assets/models/robots/Enemy.glb').read_bytes()).hexdigest()
        payload=self.folder/'payload'
        metadata=e.stage_resources(self.request,payload)
        self.assertEqual(metadata['title'],'جنگ قلمرو رنگی بهزاد')
        self.assertEqual(metadata['modes'],['solo_ai','lan'])
        self.assertEqual(sorted(p.name for p in (payload/'levels').glob('*.json')),['island01.json','terrain_showcase.json'])
        self.assertEqual(read_level('island01.json').width, LevelDocument.load(payload/'levels'/'island01.json').data['width'])
        self.assertTrue((payload/'assets/models/robots/Player.glb').is_file())
        self.assertEqual(old_hash, hashlib.sha256((payload/'assets/models/robots/Enemy.glb').read_bytes()).hexdigest())
        self.assertEqual(old_hash, hashlib.sha256((e.ROOT/'assets/models/robots/Enemy.glb').read_bytes()).hexdigest())
        with self.assertRaises(e.ExportError):
            e.stage_resources(self.request,payload)  # Doesn't erase previous stage.

    def test_png_icon_and_splash_are_converted_in_isolated_stage(self):
        from PIL import Image
        image = self.folder / 'icon.png'; splash=self.folder/'splash.png'
        Image.new('RGBA',(310,256),'purple').save(image)
        Image.new('RGB',(310,140),'blue').save(splash)
        req=e.ExportRequest('game','Game',(self.first,),icon=image,splash=splash)
        stage=self.folder/'converted'
        e.stage_resources(req,stage)
        with Image.open(stage/'assets/branding/icon.ico') as icon:
            self.assertEqual(icon.format,'ICO')
        with Image.open(stage/'assets/branding/splash.jpg') as spl:
            self.assertEqual(spl.format,'JPEG')
        self.assertEqual(image.read_bytes()[:8],b'\x89PNG\r\n\x1a\n')

    def test_build_command_is_game_only_and_packs_selected_payload(self):
        stage=self.folder/'payload';stage.mkdir()
        for name in ('assets','levels','config'):(stage/name).mkdir()
        (stage/'export_manifest.json').write_text('{}')
        cmd=e.game_builder_args(Path('python.exe'),self.request,stage,self.folder/'build')
        self.assertEqual(Path(cmd[-1]).name,'release_game.py')
        self.assertNotIn('main.py',cmd)
        self.assertIn('--onedir',cmd)
        self.assertIn('--windowed',cmd)
        self.assertIn('PIL.PngImagePlugin',cmd)
        self.assertIn('gltf',cmd)
        self.assertEqual(cmd.count('--add-data'),4)
        self.assertEqual(cmd[cmd.index('--specpath')+1],str(self.folder/'build/spec'))
        for directory in ('assets','levels','config'):
            self.assertIn(str(stage/directory), '\n'.join(cmd))

    def test_verification_requires_every_selected_map_and_models(self):
        rel=self.folder/'FakeGame';rel.mkdir()
        (rel/'MyColorGame.exe').write_bytes(b'header')
        data=rel/'_internal';data.mkdir()
        manifest={'exe_name':'MyColorGame','title':'title','levels':['island01.json','terrain_showcase.json'], 'modes':['solo_ai','lan']}
        for name in ('export_manifest.json','config/game.json','assets/branding/splash.jpg',
                     'assets/models/robots/Player.glb','assets/models/robots/Enemy.glb','assets/shaders/ocean.frag',
                     'levels/island01.json','levels/terrain_showcase.json'):
            dest=data/name;dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_text(json.dumps(manifest) if name=='export_manifest.json' else 'x')
        e.verify_staged_game(rel,manifest)
        (data/'levels/terrain_showcase.json').unlink()
        with self.assertRaises(e.ExportError):e.verify_staged_game(rel,manifest)

    def test_publish_is_immutable_and_keeps_prior_release(self):
        out=self.folder/'Games';out.mkdir()
        old=out/'MyColorGame_older';old.mkdir()
        (old/'MyColorGame.exe').write_bytes(b'old good build')
        new=self.folder/'staged';new.mkdir()
        (new/'MyColorGame.exe').write_bytes(b'new build')
        path=e.publish_game(new,{'exe_name':'MyColorGame'},out)
        self.assertTrue(path.is_dir())
        self.assertEqual((old/'MyColorGame.exe').read_bytes(),b'old good build')
        self.assertEqual((path/'MyColorGame.exe').read_bytes(),b'new build')
        self.assertFalse(new.exists())

    def test_cross_volume_publish_copies_then_atomically_promotes(self):
        root=self.folder/'published';root.mkdir()
        old=root/'MyColorGame_old';old.mkdir()
        (old/'MyColorGame.exe').write_bytes(b'OLD SAFE')
        staged=self.folder/'staged';staged.mkdir()
        (staged/'MyColorGame.exe').write_bytes(b'NEW')
        original=Path.rename
        def simulate_cross_drive(source,target):
            if source == staged:
                raise OSError(errno.EXDEV, 'Cross-device link simulated')
            return original(source,target)
        with patch.object(Path,'rename',simulate_cross_drive):
            dest=e.publish_game(staged,{'exe_name':'MyColorGame'},root)
        self.assertEqual((dest/'MyColorGame.exe').read_bytes(),b'NEW')
        self.assertEqual((old/'MyColorGame.exe').read_bytes(),b'OLD SAFE')
        self.assertFalse(staged.exists())
        self.assertEqual(list(root.glob('.pending_*')),[])

    def test_cross_volume_failed_copy_keeps_good_release_and_no_partial(self):
        root=self.folder/'published';root.mkdir()
        old=root/'MyColorGame_old';old.mkdir()
        (old/'MyColorGame.exe').write_bytes(b'OLD SAFE')
        staged=self.folder/'staged';staged.mkdir()
        (staged/'MyColorGame.exe').write_bytes(b'NEW')
        original=Path.rename
        def simulate_cross_drive(source,target):
            if source == staged:
                raise OSError(errno.EXDEV, 'Cross-device link simulated')
            return original(source,target)
        def copy_then_fail(source,destination,*args,**kwargs):
            destination.mkdir()
            (destination/'INCOMPLETE').write_bytes(b'PARTIAL')
            raise OSError('Simulated interrupted copy')
        with patch.object(Path,'rename',simulate_cross_drive),patch.object(e.shutil,'copytree',copy_then_fail):
            with self.assertRaisesRegex(OSError,'interrupted'):
                e.publish_game(staged,{'exe_name':'MyColorGame'},root)
        self.assertEqual((old/'MyColorGame.exe').read_bytes(),b'OLD SAFE')
        self.assertTrue(staged.exists())
        self.assertEqual(list(root.glob('.pending_*')),[])
        self.assertEqual([x.name for x in root.iterdir()],['MyColorGame_old'])

    def test_permissions_error_cannot_trigger_copy_fallback(self):
        root=self.folder/'published';root.mkdir()
        stage=self.folder/'stage';stage.mkdir()
        with patch.object(Path,'rename',side_effect=PermissionError(errno.EACCES,'access denied')):
            with patch.object(e.shutil,'copytree') as copy:
                with self.assertRaises(PermissionError):
                    e.publish_game(stage,{'exe_name':'MyColorGame'},root)
                copy.assert_not_called()

    def test_release_entry_never_opens_editor(self):
        source=Path(release_game.__file__).read_text(encoding='utf-8')
        self.assertIn('BehzadColorTerritory(',source)
        self.assertNotIn('from editor.',source)
        self.assertNotIn('studio.main',source)
        self.assertEqual(release_game.choose_level(None,['island01.json']),None)
        for forbidden in ('../config/game.json', 'not_exported.json'):
            with self.assertRaises(ValueError):release_game.choose_level(forbidden,['island01.json'])

    def test_existing_editor_windows_builder_stays_separate(self):
        from tools import windows_builder
        self.assertIn('main.py',windows_builder.builder_args(Path('python.exe'))[-1])
        self.assertEqual(windows_builder.BUILD_VERSION,'0.17.11.1')
        batch=(e.ROOT/'BUILD_GAME_WINDOWS.bat').read_text(encoding='utf-8')
        self.assertIn('--export-game-config',batch)
        self.assertIn('BUILD_WINDOWS.bat',batch)

    def test_failed_smoke_does_not_replace_old_game(self):
        import io
        existing=self.folder/'published';existing.mkdir()
        old=existing/'MyColorGame_old';old.mkdir()
        (old/'MyColorGame.exe').write_bytes(b'GOOD')
        def fake_execute(log,label,cmd):
            if label.startswith('Compiling'):
                staged=Path(cmd[cmd.index('--distpath')+1])/'MyColorGame'
                staged.mkdir(parents=True)
                (staged/'MyColorGame.exe').write_bytes(b'untested')
                shutil.copytree(staged.parents[2]/'payload',staged/'_internal')
            elif label.startswith('Live GPU'):
                raise e.ExportError('Simulated GPU failure: not verified')
            else:
                raise AssertionError(label)
        with patch.object(e, 'publish_game', side_effect=AssertionError('Must not publish after failed smoke')):
            with self.assertRaisesRegex(e.ExportError,'GPU failure'):
                e.run_export(self._request_file(),io.StringIO(),Path('python.exe'),fake_execute)
        self.assertEqual((old/'MyColorGame.exe').read_bytes(), b'GOOD')

    def test_mocked_success_requires_report_for_every_map(self):
        import io
        root=self.folder/'publications'
        seen=[]
        real_publish=e.publish_game
        def fake_execute(log,label,cmd):
            if label.startswith('Compiling'):
                staged=Path(cmd[cmd.index('--distpath')+1])/'MyColorGame'
                staged.mkdir(parents=True)
                (staged/'MyColorGame.exe').write_bytes(b'FAKE NOT WINDOWS')
                shutil.copytree(staged.parents[2]/'payload',staged/'_internal')
            elif label.startswith('Live GPU'):
                seen.append(label)
                report=Path(cmd[cmd.index('--smoke-report')+1])
                report.write_text('STANDALONE_GPU_PASS\n',encoding='ascii')
            else:raise AssertionError(label)
        # This is explicitly a mock pipeline test, not a GPU qualification.
        with patch.object(e,'publish_game',side_effect=lambda path,manifest:real_publish(path,manifest,root)):
            result=e.run_export(self._request_file(),io.StringIO(),Path('python.exe'),fake_execute)
        self.assertEqual(len(seen),2)
        self.assertTrue((result/'MyColorGame.exe').is_file())
        self.assertEqual(sorted(x.name for x in (result/'_internal'/'levels').glob('*.json')),
                         ['island01.json','terrain_showcase.json'])

    def _request_file(self):
        path=self.folder/'request.json'
        path.write_text(json.dumps({'title':self.request.title,
            'exe_name':self.request.exe_name,
            'levels':[str(p) for p in self.request.levels],
            'modes':list(self.request.modes)},ensure_ascii=False),encoding='utf-8')
        return path


if __name__=='__main__':unittest.main()
