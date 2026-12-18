import unittest
import math
from game.core.state import ArenaSpec, Match
from game.core.resources import read_level

class RulesTest(unittest.TestCase):
    def setUp(self):
        self.spec=ArenaSpec(width=10,height=8,blocked=((4,2),(5,5)),spawns=((1,3),(8,4)),duration=30)
        self.match=Match(self.spec)

    def test_initial_spawns_capture_two_tiles(self):
        self.assertEqual(self.match.score,{1:1,2:1})
        self.assertEqual(self.match.owner[3][1],1)
        self.assertEqual(self.match.owner[4][8],2)

    def test_reclaim_adjusts_both_scores(self):
        self.match._claim(3,3,1)
        self.assertEqual(self.match.score[1],2)
        self.match._claim(3,3,2)
        self.assertEqual(self.match.score[1],1)
        self.assertEqual(self.match.score[2],2)

    def test_duplicate_claim_no_extra_score(self):
        self.match._claim(0,0,1)
        self.match._claim(0,0,1)
        self.assertEqual(self.match.score[1],2)

    def test_blocked_tile_cannot_capture(self):
        self.match._claim(4,2,1)
        self.assertEqual(self.match.owner[2][4],0)
        self.assertEqual(self.match.score[1],1)

    def test_movement_is_normalized_for_diagonals(self):
        p=self.match.runners[1]
        initial=p.x,p.y
        self.match.tick(.05,{1:(1,1)})
        self.assertAlmostEqual(math.hypot(p.x-initial[0],p.y-initial[1]), self.spec.player_speed*.05,places=5)

    def test_zero_time_does_not_change_state(self):
        original=self.match.snapshot()
        self.match.tick(0)
        self.assertEqual(original,self.match.snapshot())

    def test_outside_bounds_collides(self):
        self.assertTrue(self.match._collides(-99,0))
        self.assertTrue(self.match._collides(99,0))

    def test_obstacles_block_runner(self):
        x,y=self.match.cell_center(4,2)
        self.assertTrue(self.match._collides(x,y))
        x,y=self.match.cell_center(3,2)
        self.assertFalse(self.match._collides(x,y))

    def test_scores_equal_owned_cells(self):
        for i in range(60):self.match.tick(.025,{1:(1,0),2:(-1,0)})
        for i in (1,2):
            self.assertEqual(self.match.score[i],sum(v==i for row in self.match.owner for v in row))

    def test_winner_after_time_limit(self):
        self.match._claim(2,3,1)
        for i in range(600):self.match.tick(.05)
        self.assertTrue(self.match.finished)
        self.assertEqual(self.match.winner,1)
        self.assertEqual(self.match.remaining,0)

    def test_pause_freezes_match(self):
        self.match.paused=True
        self.match.tick(.1,{1:(1,0)})
        self.assertEqual(self.match.elapsed,0)

    def test_finished_disables_movement(self):
        self.match.finished=True
        original=self.match.snapshot()
        self.match.tick(.05,{1:(1,0)})
        self.assertEqual(self.match.snapshot(),original)

    def test_valid_level_file(self):
        spec=read_level()
        self.assertEqual(spec.width,14)
        self.assertEqual(spec.height,10)
        self.assertEqual(spec.duration,180)

    def test_invalid_spawn_rejected(self):
        with self.assertRaises(ValueError):
            ArenaSpec(width=8,height=6,blocked=((1,1),),spawns=((1,1),(7,5))).validate()

    def test_negative_or_oversize_dt_rejected(self):
        with self.assertRaises(ValueError):self.match.tick(-.01)
        with self.assertRaises(ValueError):self.match.tick(.2)

if __name__=='__main__':unittest.main()
