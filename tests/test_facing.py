"""Regression coverage for robot forward movement / visual alignment.

These tests intentionally run WITHOUT Panda3D, alongside Windows EXE tests.
The staged Windows smoke-test verifies the real Panda3D quaternion too.
"""
import math
import unittest
from pathlib import Path

from game.core.state import ArenaSpec, Match
from game.player.orientation import MODEL_FORWARD_OFFSET_DEG, model_heading


class FacingTest(unittest.TestCase):
    def test_robot_face_is_reversed_relative_to_panda_default(self):
        # Existing robot procedural construction: eyes, visor and boots are
        # placed toward negative local Y, not positive local Y.
        source = (Path(__file__).resolve().parents[1] / 'game/player/robot.py').read_text(encoding='utf-8')
        self.assertIn('scene.add_sphere(self.helmet,0,-.54,2.11', source)
        self.assertIn('self.pose.setH(model_heading(self.last_heading))', source)
        self.assertEqual(MODEL_FORWARD_OFFSET_DEG, 180.0)

    def test_visual_face_matches_all_eight_movement_directions_for_both_players(self):
        directions = ((0,1), (1,0), (0,-1), (-1,0),
                      (1,1), (-1,1), (1,-1), (-1,-1))
        for player in (1,2):
            for dx,dy in directions:
                with self.subTest(player=player, movement=(dx,dy)):
                    # Fresh match every time, so collisions do not confuse heading.
                    match=Match(ArenaSpec(width=10,height=8,spawns=((2,3),(7,4))))
                    match.tick(1/60, {player:(dx,dy)})
                    heading=match.runners[player].heading
                    rendered=math.radians(model_heading(heading))
                    # Panda3D heading: positive Y rotates toward negative X.
                    # Our face is LOCAL NEGATIVE Y: (sin(H), -cos(H)).
                    visual_x, visual_y = math.sin(rendered), -math.cos(rendered)
                    length=math.hypot(dx,dy)
                    self.assertAlmostEqual(visual_x,dx/length,places=7)
                    self.assertAlmostEqual(visual_y,dy/length,places=7)

    def test_heading_wraps_correctly_and_does_not_change_simulation(self):
        for h in (-1080,-720,-180,-90,0,90,180,270,720,1080):
            with self.subTest(heading=h):
                corrected=model_heading(h)
                self.assertTrue(0 <= corrected < 360)
                self.assertAlmostEqual((corrected-h)%360, 180)

    def test_stage_exe_smoke_checks_facing_in_panda3d(self):
        main=(Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
        self.assertIn('robot.pose.getQuat(app.world.root).xform(Vec3(0, -1, 0))', main)
        self.assertIn('if aligned < 0.995:', main)


if __name__ == '__main__':
    unittest.main()
