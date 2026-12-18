"""Regressions: closing game/editor must end looping music and owned child games."""
import ast
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from game.audio.lifecycle import stop_audio, silence_app
from editor.child_processes import GameChildren

ROOT=Path(__file__).resolve().parents[1]


class FakeProc:
    def __init__(self, exited=False, hang=False):
        self.exited=exited
        self.hang=hang
        self.terminated=0
        self.killed=0
        self.waited=0
    def poll(self):return 0 if self.exited else None
    def terminate(self):self.terminated+=1;self.exited=not self.hang
    def kill(self):self.killed+=1;self.exited=True
    def wait(self,timeout=None):
        self.waited+=1
        if not self.exited:raise subprocess.TimeoutExpired(['demo'],timeout)
        return 0


class AudioProcessLifecycleTests(unittest.TestCase):
    def test_music_and_sound_effects_are_all_stopped(self):
        music=Mock();effects={'start':Mock(),'claim':Mock()}
        mgr=Mock()
        stop_audio(music,effects,[mgr])
        for sound in (music,*effects.values()):
            sound.stop.assert_called_once_with()
            sound.setLoop.assert_called_once_with(False)
        mgr.stopAllSounds.assert_called_once_with()

    def test_audio_shutdown_is_best_effort_and_idempotent(self):
        broken=Mock()
        broken.stop.side_effect=RuntimeError('device removed')
        sound=Mock()
        stop_audio(broken,{'claim':sound},[Mock()])
        sound.stop.assert_called_once()
        stop_audio(broken,{'claim':sound},[])

    def test_app_managers_are_included(self):
        a=Mock();a.music=Mock();a.effects={'x':Mock()}
        a.sfxManagerList=[Mock(),Mock()];a.musicManager=Mock()
        silence_app(a)
        self.assertEqual(a.musicManager.stopAllSounds.call_count,1)
        self.assertEqual(a.sfxManagerList[0].stopAllSounds.call_count,1)

    def test_editor_closes_every_owned_live_game_only(self):
        a,b,c=FakeProc(),FakeProc(),FakeProc(exited=True)
        spawns=iter([a,b,c])
        children=GameChildren(popen=lambda *args,**kwargs:next(spawns))
        for _ in range(3):children.start(['fake'],cwd='.')
        children.close_all()
        self.assertEqual([a.terminated,b.terminated,c.terminated],[1,1,0])
        children.close_all()
        self.assertEqual(a.terminated,1)

    def test_editor_forces_hung_game_to_exit(self):
        hung=FakeProc(hang=True)
        children=GameChildren(popen=lambda *args,**kwargs:hung)
        children.start(['fake'],cwd='.')
        children.close_all(timeout=0.01)
        self.assertEqual(hung.terminated,1)
        self.assertEqual(hung.killed,1)

    def test_real_child_is_reaped_on_editor_close(self):
        children=GameChildren()
        p=children.start([sys.executable,'-c','import time;time.sleep(60)'],cwd=str(ROOT))
        try:
            self.assertIsNone(p.poll())
            children.close_all()
            self.assertIsNotNone(p.poll())
        finally:
            if p.poll() is None:
                p.kill();p.wait()

    def test_entrypoint_always_destroys_game(self):
        tree=ast.parse((ROOT/'main.py').read_text(encoding='utf-8'))
        finally_nodes=[n for n in ast.walk(tree) if isinstance(n,ast.Try) and n.finalbody]
        self.assertTrue(any('app.destroy()' in ast.unparse(t) for n in finally_nodes for t in n.finalbody))
        self.assertIn('if app is not None:',(ROOT/'main.py').read_text(encoding='utf-8'))

    def test_window_close_calls_audio_cleanup(self):
        source=(ROOT/'game/app.py').read_text(encoding='utf-8')
        for phrase in ('def userExit(', 'def destroy(', 'silence_app(self)', 'self._shutdown_resources()'):
            self.assertIn(phrase,source)

    def test_editor_close_owns_games_even_without_normal_close(self):
        source=(ROOT/'editor/studio.py').read_text(encoding='utf-8')
        self.assertIn('self.game_children.start(',source)
        self.assertIn('studio._close_games()',source)
        self.assertIn('self._close_games()\n            self.root.destroy()',source)


if __name__=='__main__':unittest.main()
