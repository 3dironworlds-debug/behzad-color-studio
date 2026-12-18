"""Visual-only cinematic performance regression coverage."""
import math
import unittest
from game.player.cinematic_performance import CinematicPerformance

class CinematicPerformanceTests(unittest.TestCase):
    def test_sprint_enters_and_leaves_smoothly(self):
        c=CinematicPerformance()
        first=c.update(1/60,moving=True,boosted=True,finished=False,won=False,now=0.)
        self.assertGreater(first.sprint,0.)
        self.assertLess(first.sprint,1.)
        for i in range(90):
            pose=c.update(1/60,moving=True,boosted=True,finished=False,won=False,now=i/60)
        self.assertGreater(pose.sprint,.99)
        self.assertLess(pose.pitch,-6.)
        for i in range(90):
            pose=c.update(1/60,moving=False,boosted=False,finished=False,won=False,now=2+i/60)
        self.assertLess(pose.sprint,.01)

    def test_winner_and_loser_have_different_visual_states(self):
        a,b=CinematicPerformance(),CinematicPerformance()
        for i in range(90):
            wa=a.update(1/60,moving=False,boosted=False,finished=True,won=True,now=i/60)
            lo=b.update(1/60,moving=False,boosted=False,finished=True,won=False,now=i/60)
        self.assertGreater(wa.celebration,.99)
        self.assertGreater(lo.defeat,.99)
        self.assertGreater(wa.lift,0.)
        self.assertLess(lo.lift,0.)

    def test_bomb_power_and_knockback_decay(self):
        c=CinematicPerformance();c.trigger('blast')
        pose=c.update(1/60,moving=False,boosted=False,finished=False,won=False,now=0.)
        self.assertGreater(pose.impact,0.)
        self.assertGreater(pose.glow,0.)
        for i in range(180):
            pose=c.update(1/60,moving=False,boosted=False,finished=False,won=False,now=i/60)
        self.assertLess(pose.impact,.0001)
        self.assertLess(pose.glow,.001)

    def test_determinism_across_equal_steps(self):
        a,b=CinematicPerformance(),CinematicPerformance()
        for i in range(60):
            t=i/60
            x=a.update(1/60,moving=True,boosted=i<30,finished=False,won=False,now=t)
            y=b.update(1/60,moving=True,boosted=i<30,finished=False,won=False,now=t)
            self.assertEqual(x,y)

    def test_invalid_data_rejected(self):
        c=CinematicPerformance()
        for delta in (-.1,.4,float('nan')):
            with self.assertRaises(ValueError):
                c.update(delta,moving=True,boosted=False,finished=False,won=False,now=0.)
        with self.assertRaises(ValueError):c.trigger('unknown')

    def test_no_unbounded_visual_offset(self):
        c=CinematicPerformance()
        for i in range(1200):
            if i%50==0:c.trigger('power')
            p=c.update(1/60,moving=True,boosted=True,finished=False,won=False,now=i/60)
            self.assertTrue(all(math.isfinite(n) for n in vars(p).values()))
            self.assertLess(abs(p.pitch),25.)
            self.assertLess(abs(p.roll),20.)
            self.assertLess(abs(p.lift),.5)
            self.assertLess(p.scale,1.2)

    def test_robot_source_uses_visual_mount_only(self):
        from pathlib import Path
        src=(Path(__file__).resolve().parents[1]/'game/player/robot.py').read_text(encoding='utf-8')
        self.assertIn('self.skinned_mount.setP(mixed.visual_lean+cinematic.pitch)',src)
        self.assertIn('self.skinned_mount.setR(mixed.turn_roll+cinematic.roll)',src)
        self.assertIn('self.skinned_mount.setZ(mixed.bounce+cinematic.lift)',src)
        self.assertIn('self.cinematic_performance.trigger(event)',src)
