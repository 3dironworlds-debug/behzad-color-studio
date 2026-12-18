"""Tests for Color Territory's 0.4 special ability; rules must remain pure."""
import unittest
from game.core.state import ArenaSpec,Match

class ColorBombTests(unittest.TestCase):
    def match(self,**kw):
        return Match(ArenaSpec.from_dict(dict(width=12,height=8,spawns=[[2,3],[9,4]],
                                  blocked=[[4,3],[3,4]],**kw)))

    def test_color_bomb_captures_circular_cluster_and_not_wall(self):
        m=self.match()
        events=m.use_color_bomb(1)
        self.assertGreaterEqual(len(events),4)
        self.assertEqual(m.owner[3][4],0)
        self.assertEqual(m.owner[4][3],0)
        self.assertEqual(m.owner[3][2],1)
        self.assertEqual(m.bomb_cooldown[1],22)
        self.assertEqual(m.score[1],sum(1 for row in m.owner for c in row if c==1))

    def test_color_bomb_cooldown_blocks_spam_then_recovers(self):
        m=self.match()
        self.assertIsNotNone(m.use_color_bomb(1))
        self.assertIsNone(m.use_color_bomb(1))
        for _ in range(220):m.tick(.1,{})
        self.assertAlmostEqual(m.bomb_cooldown[1],0)
        self.assertIsNotNone(m.use_color_bomb(1))

    def test_color_bomb_works_for_second_player(self):
        m=self.match()
        self.assertIsNotNone(m.use_color_bomb(2))
        self.assertEqual(m.bomb_cooldown[2],22)
        self.assertEqual(m.bomb_cooldown[1],0)

    def test_color_bomb_disabled_and_paused(self):
        m=self.match(color_bomb_enabled=False)
        self.assertIsNone(m.use_color_bomb(1))
        m=self.match()
        m.paused=True
        self.assertIsNone(m.use_color_bomb(1))
        m.paused=False
        m.finished=True
        self.assertIsNone(m.use_color_bomb(1))
        with self.assertRaises(ValueError):m.use_color_bomb(3)

    def test_owner_recovery_after_opponent_bomb(self):
        m=self.match()
        # Simulate a contested area without changing the valid spawn positions.
        m._claim(8,4,1)
        assert m.owner[4][8]==1
        m.use_color_bomb(2)
        self.assertEqual(m.owner[4][8],2)
        self.assertEqual(m.score[1],sum(row.count(1) for row in m.owner))
        self.assertEqual(m.score[2],sum(row.count(2) for row in m.owner))

if __name__=='__main__':unittest.main()
