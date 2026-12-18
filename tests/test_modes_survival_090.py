"""0.9 regression: four real victory modes, seeded waves, LAN and editor persistence."""
import copy
import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from game.core.modes import MatchRules, VICTORY_MODES
from game.core.state import ArenaSpec, Match
from game.core.resources import read_level
from game.network.protocol import level_data,apply_snapshot
from game.ui.lobby import LobbySelection
from editor.model import LevelDocument

ROOT=Path(__file__).resolve().parents[1]

class MatchModes090(unittest.TestCase):
    def base(self,mode='timed',**options):
        rules=MatchRules.from_dict({'victory_mode':mode,**options})
        return replace(ArenaSpec(),match_rules=rules)

    def test_old_maps_default_to_timed(self):
        self.assertEqual(ArenaSpec.from_dict({'width':14,'height':10}).match_rules.victory_mode,'timed')

    def test_all_shipped_maps_validate(self):
        for path in (ROOT/'levels').glob('*.json'):
            spec=ArenaSpec.from_dict(json.loads(path.read_text(encoding='utf-8')))
            self.assertGreater(spec.width,7,path.name)

    def test_four_modes_have_explicit_names(self):
        self.assertEqual(set(VICTORY_MODES),{'timed','territory','score','survival'})

    def test_reject_unknown_and_bad_values(self):
        bad=({'victory_mode':'infinite'}, {'territory_percent':101},
             {'score_target':True},{'survival_wave_period':float('nan')},
             {'survival_wave_period':0},{'survival_intensity':12},
             {'survival_seed':-2},{'unsupported':1})
        for data in bad:
            with self.subTest(data=data),self.assertRaises(ValueError):MatchRules.from_dict(data)

    def test_time_mode_unchanged(self):
        m=Match(replace(self.base(),duration=15))
        for _ in range(150):m.tick(.1)
        self.assertTrue(m.finished)
        self.assertEqual(m.finish_reason,'time')
        self.assertEqual(m.winner,0)

    def test_territory_ends_as_soon_as_target_reached(self):
        m=Match(self.base('territory',territory_percent=35))
        for y in range(m.spec.height):
            for x in range(m.spec.width):
                m._claim(x,y,1)
                m._finish_if_needed()
                if m.finished:break
            if m.finished:break
        self.assertEqual(m.finish_reason,'territory')
        self.assertEqual(m.winner,1)
        self.assertLess(m.elapsed,m.spec.duration)

    def test_territory_uses_owned_cells_not_double_score(self):
        m=Match(self.base('territory',territory_percent=35))
        m.score[1]=1000
        m.tick(.05)
        self.assertFalse(m.finished)

    def test_score_mode_uses_weighted_points(self):
        m=Match(self.base('score',score_target=5))
        for x in range(1,7):m._claim(x,0,1)
        m.tick(.01)
        self.assertTrue(m.finished)
        self.assertEqual(m.finish_reason,'score')

    def test_score_target_rejects_impossible_map(self):
        with self.assertRaises(ValueError):
            replace(self.base('score',score_target=800),width=8,height=6).validate()

    def test_survival_wave_is_repeatable_and_bounded(self):
        spec=replace(self.base('survival',survival_wave_period=3,survival_seed=7,survival_intensity=4),duration=35)
        a=Match(spec);b=Match(spec)
        for _ in range(32):a.tick(.1);b.tick(.1)
        self.assertEqual(a.hazards,b.hazards)
        self.assertGreaterEqual(a.wave_number,1)
        self.assertEqual(len(a.hazards),4)
        self.assertTrue(all(0<=z['x']<spec.width and 0<=z['y']<spec.height for z in a.hazards))

    def test_hazards_warn_then_neutralize_owned_cell(self):
        spec=replace(self.base('survival',survival_wave_period=3,survival_intensity=1),duration=35)
        m=Match(spec)
        for y in range(spec.height):
            for x in range(spec.width):m._claim(x,y,1)
        for _ in range(31):m.tick(.1)
        self.assertTrue(any(not z['hit'] for z in m.hazards))
        start=m.score[1]
        for _ in range(10):m.tick(.1)
        self.assertTrue(any(z['hit'] for z in m.hazards))
        self.assertLess(m.score[1],start)
        self.assertEqual(m.score[1],sum(v==1 for row in m.owner for v in row))

    def test_survival_has_a_time_limit_and_result(self):
        m=Match(replace(self.base('survival',survival_wave_period=3),duration=15))
        for _ in range(150):m.tick(.1)
        self.assertTrue(m.finished)
        self.assertEqual(m.finish_reason,'survival')

    def test_snapshot_carries_waves_and_lan_applies(self):
        spec=replace(self.base('survival',survival_wave_period=3),duration=30)
        host=Match(spec);guest=Match(ArenaSpec.from_dict(level_data(spec)))
        for _ in range(34):host.tick(.1)
        snap=json.loads(json.dumps(host.snapshot()))
        apply_snapshot(guest,snap)
        self.assertEqual(host.hazards,guest.hazards)
        self.assertEqual(host.wave_number,guest.wave_number)
        self.assertEqual(guest.score,host.score)

    def test_lan_rejects_hostile_hazard(self):
        match=Match(self.base('survival'))
        payload=json.loads(json.dumps(match.snapshot()))
        payload['hazards']=[dict(x=999,y=0,delay=.2,ttl=2.,hit=False)]
        with self.assertRaises(ValueError):apply_snapshot(match,payload)

    def test_lan_rejects_nan_and_duplicates(self):
        match=Match(self.base('survival'))
        payload=json.loads(json.dumps(match.snapshot()))
        z=dict(x=1,y=2,delay=.2,ttl=2.,hit=False)
        payload['hazards']=[z,dict(z)]
        with self.assertRaises(ValueError):apply_snapshot(match,payload)
        payload['hazards']=[dict(z,delay=float('nan'))]
        with self.assertRaises(ValueError):apply_snapshot(match,payload)

    def test_editor_rules_roundtrip_undo_redo(self):
        d=LevelDocument.blank()
        before=copy.deepcopy(d.data['match_rules'])
        after=MatchRules(victory_mode='survival',survival_intensity=5).to_dict()
        self.assertTrue(d.update_properties(match_rules=after))
        self.assertTrue(d.undo())
        self.assertEqual(d.data['match_rules'],before)
        self.assertTrue(d.redo())
        with TemporaryDirectory() as tmp:
            d.save(Path(tmp)/'custom.json')
            self.assertEqual(LevelDocument.load(Path(tmp)/'custom.json').data['match_rules'],after)

    def test_ai_replans_around_active_storm_hazards(self):
        from game.ai.opponent import TerritoryBot
        m=Match(self.base('survival'))
        m.hazards=[{'x':4,'y':4,'delay':.2,'ttl':2.,'hit':False}]
        ai=TerritoryBot('hard')
        routes=ai._paths(m,(3,4))
        self.assertNotIn((4,4),routes)
        self.assertIn((5,4),routes)  # can safely route around the hazard

    def test_lobby_can_cycle_rule_independently_of_local_ai(self):
        lobby=LobbySelection.discover()
        lobby.set_mode('solo_ai')
        prior=lobby.victory_mode
        lobby.cycle_victory()
        self.assertNotEqual(prior,lobby.victory_mode)
        self.assertEqual(lobby.mode,'solo_ai')
        for _ in range(3):lobby.cycle_victory()
        self.assertEqual(lobby.victory_mode,prior)

    def test_survival_arena_is_a_playable_template(self):
        spec=read_level('survival_arena.json')
        self.assertEqual(spec.match_rules.victory_mode,'survival')
        self.assertTrue(spec.scene_settings.rain_enabled)
        self.assertTrue(spec.water_enabled)

    def test_frozen_builder_runs_survival_graphics_smoke(self):
        code=(ROOT/'tools'/'windows_builder.py').read_text(encoding='utf-8')
        self.assertIn('smoke_test_survival_theme(log)',code)
        self.assertIn('survival_arena.json',code)
        game=(ROOT/'main.py').read_text(encoding='utf-8')
        self.assertIn('No visible 3D hazard warning markers',game)

if __name__=='__main__':unittest.main()
