"""0.16.4: prevent the Windows frozen-EXE GLB smoke-test frame delta crash.

The Windows 0.16.3 build log proved PyInstaller completed successfully, but
main.smoke_test sent 0.46 seconds as ONE animation frame, while production
controllers only accept frames <= 0.25 seconds.  Keep that safety validation.
"""
from __future__ import annotations

import ast
from pathlib import Path
import unittest

from game.core.animation import RunnerMotion
from game.player.skeletal_animation import SkeletalAnimationController
from main import _advance_smoke_actor
from tools.animation_diagnostics import ProbeActor

ROOT = Path(__file__).resolve().parents[1]
CLIPS = {'idle': 'Idle_Subtle', 'run': 'Walk',
         'hit': 'Hit_Chest', 'knockback': 'Hit_Knockback_RM'}


class SmokeRunner:
    """Lightweight equivalent of Robot's visual animation path, no GPU needed."""
    def __init__(self):
        self.motion = RunnerMotion()
        self.actor = ProbeActor()
        self.skeletal = SkeletalAnimationController(self.actor, CLIPS)
        self.calls = []

    def update(self, dt, now):
        self.calls.append((dt, now))
        pose = self.motion.advance(dt, True)
        self.skeletal.update(dt, moving=True, activity=pose['activity'], now=now)


class WindowsFrozenSmokeAnimationTests(unittest.TestCase):
    def test_old_046_second_single_frame_would_fail(self):
        robot = SmokeRunner()
        with self.assertRaisesRegex(ValueError, 'Invalid animation frame delta'):
            robot.update(.46, 0)

    def test_reaction_probe_reaches_046_seconds_through_legal_frames(self):
        for team in (1, 2):
            with self.subTest(team=team):
                robot = SmokeRunner()
                self.assertTrue(robot.skeletal.react('hit'))
                _advance_smoke_actor(robot, .46)
                self.assertAlmostEqual(sum(dt for dt, _ in robot.calls), .46)
                self.assertAlmostEqual(robot.calls[-1][1], .46)
                self.assertTrue(all(0 < dt <= .25 for dt, _ in robot.calls))
                self.assertTrue(all(now2 > now1 for (_, now1), (_, now2)
                                    in zip(robot.calls, robot.calls[1:])))
                self.assertGreater(robot.skeletal.last_pose.reaction_weight, 0)
                robot.update(.01, .47)
                robot.update(.16, .63)
                self.assertGreater(robot.skeletal.walk_weight, 0)
                self.assertEqual(robot.actor.effects['Hit_Chest'], 0.)
                self.assertIn(('stop', 'Hit_Chest'), robot.actor.events)

    def test_invalid_probe_durations_rejected_without_animation_mutation(self):
        robot = SmokeRunner()
        for duration in (-1, float('inf'), float('nan'), 2.01):
            with self.subTest(duration=duration), self.assertRaises(ValueError):
                _advance_smoke_actor(robot, duration)
        self.assertEqual(robot.calls, [])
        _advance_smoke_actor(robot, 0)
        self.assertEqual(robot.calls, [])

    def test_actual_frozen_smoke_calls_safe_reaction_helper(self):
        source = (ROOT / 'main.py').read_text(encoding='utf-8')
        tree = ast.parse(source)
        smoke = next(f for f in tree.body
                     if isinstance(f, ast.FunctionDef) and f.name == 'smoke_test')
        helper_calls = [node for node in ast.walk(smoke)
                        if isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Name)
                        and node.func.id == '_advance_smoke_actor']
        self.assertEqual(len(helper_calls), 1)
        self.assertEqual(ast.literal_eval(helper_calls[0].args[1]), .46)
        for node in ast.walk(smoke):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == 'update' and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == 'robot' and node.args):
                if isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, (int, float)):
                    self.assertLessEqual(node.args[0].value, .25)


if __name__ == '__main__':
    unittest.main()
