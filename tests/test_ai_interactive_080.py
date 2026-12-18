"""0.8 game-specific opponent and interactive-arena regression suite.

These assertions exercise genuine rules/AI and JSON/LAN, not UI screenshots.
"""
from __future__ import annotations
from dataclasses import replace
from pathlib import Path
import json
import tempfile
import unittest
from game.ai.opponent import TerritoryBot, DIFFICULTIES
from game.core.state import ArenaSpec, Match
from game.core.interactions import INTERACTIVE_COOLDOWNS
from editor.model import LevelDocument
from game.core.resources import read_level
from game.network.protocol import encode, decode, level_data, apply_snapshot
from game.ui.lobby import LobbySelection
from game.territory.themes import THEMES

ROOT=Path(__file__).resolve().parents[1]


class AITest(unittest.TestCase):
    def test_difficulty_levels_and_validation(self):
        self.assertEqual(DIFFICULTIES, ('easy','normal','hard'))
        for profile in DIFFICULTIES:
            self.assertEqual(TerritoryBot(profile).player,2)
        for bad in ('insane','',None):
            with self.assertRaises(ValueError):TerritoryBot(bad)

    def test_planner_never_selects_blocked_cell(self):
        match=Match(ArenaSpec())
        bot=TerritoryBot('hard')
        bot._plan(match)
        self.assertTrue(bot.route)
        self.assertFalse(any(cell in match.blocked for cell in bot.route))

    def test_ai_moves_and_captures_in_game_loop(self):
        match=Match(ArenaSpec())
        bot=TerritoryBot('easy')
        initial=match.score[2]
        for step in range(360):
            movement,action=bot.step(match,1/60)
            self.assertEqual(action,None) # easy difficulty does not use abilities
            match.tick(1/60,{2:movement})
        self.assertGreater(match.score[2],initial+2)

    def test_bot_deterministic_for_same_level(self):
        def run():
            m=Match(ArenaSpec());b=TerritoryBot('normal')
            for _ in range(240):
                vector,action=b.step(m,1/60)
                if action=='bomb':m.use_color_bomb(2)
                elif action=='grenade':m.throw_grenade(2)
                elif action:m.use_ability(2,action)
                m.tick(1/60,{2:vector})
            return (m.snapshot()['scores'],m.runners[2].x,m.runners[2].y)
        self.assertEqual(run(),run())

    def test_bot_does_not_teleport_through_wall(self):
        m=Match(ArenaSpec(width=8,height=6,blocked=((3,1),(3,2),(3,3),(3,4)),spawns=((1,3),(6,3))))
        bot=TerritoryBot('hard')
        for _ in range(600):
            direction,_=bot.step(m,1/60)
            m.tick(1/60,{2:direction})
            self.assertNotIn(m.world_cell(m.runners[2].x,m.runners[2].y),m.blocked)

    def test_paused_bot_does_not_move(self):
        m=Match(ArenaSpec())
        m.paused=True
        self.assertEqual(TerritoryBot().step(m,.016),((0.,0.),None))

    def test_lobby_modes_and_difficulty_selection(self):
        selection=LobbySelection.discover()
        selection.set_mode('solo_ai')
        self.assertEqual(selection.mode,'solo_ai')
        selection.cycle_ai_difficulty(1)
        self.assertEqual(selection.ai_difficulty,'hard')
        selection.cycle_ai_difficulty(1)
        self.assertEqual(selection.ai_difficulty,'easy')
        selection.set_mode('local_two_players')
        with self.assertRaises(ValueError):selection.set_mode('battle_royale')


class InteractiveTests(unittest.TestCase):
    def test_previously_shipped_maps_still_load(self):
        for name in ('island01','storm_arena','studio_demo','neon_city'):
            self.assertEqual(read_level(name+'.json').interactive_cells,())

    def test_demo_map_is_valid_and_has_both_devices(self):
        spec=read_level('prism_gardens.json')
        self.assertEqual(spec.theme,'prism_garden')
        self.assertEqual({kind for _,_,kind in spec.interactive_cells},
                         {'speed_pad','paint_fountain'})
        self.assertEqual(len(spec.interactive_cells),4)
        self.assertIn('prism_garden',THEMES)

    def test_device_coordinates_and_overlaps_rejected(self):
        spec=ArenaSpec()
        invalid=[((1,4,'speed_pad'),),((4,2,'speed_pad'),(4,2,'paint_fountain')),
                 ((1,4,'unknown'),),((44,0,'speed_pad'),),
                 ((2,2,'speed_pad'),(2,2,'speed_pad'))]
        for values in invalid:
            with self.subTest(values=values):
                with self.assertRaises(ValueError):replace(spec,interactive_cells=values).validate()

    def test_editor_interaction_paint_undo_redo_and_save(self):
        doc=LevelDocument.blank()
        self.assertTrue(doc.paint(3,3,'speed_pad'))
        self.assertTrue(doc.paint(4,3,'paint_fountain'))
        self.assertEqual(len(doc.data['interactive_cells']),2)
        self.assertTrue(doc.undo())
        self.assertEqual(len(doc.data['interactive_cells']),1)
        self.assertTrue(doc.redo())
        with tempfile.TemporaryDirectory() as temp:
            path=doc.save(Path(temp)/'new.json')
            self.assertEqual(len(LevelDocument.load(path).data['interactive_cells']),2)

    def test_devices_disappear_when_erased_or_blocked(self):
        doc=LevelDocument.blank()
        doc.paint(3,3,'speed_pad')
        doc.paint(3,3,'block')
        self.assertEqual(doc.data['interactive_cells'],[])
        doc.paint(3,3,'erase')
        doc.paint(3,3,'paint_fountain')
        self.assertEqual(len(doc.data['interactive_cells']),1)
        doc.paint(3,3,'erase')
        self.assertEqual(doc.data['interactive_cells'],[])

    def test_fountain_captures_adjacent_cells_and_obeys_shared_cooldown(self):
        doc=LevelDocument.blank(width=8,height=6)
        doc.paint(3,3,'paint_fountain')
        m=Match(ArenaSpec.from_dict(doc.data))
        x,y=m.cell_center(3,3)
        mover=m.runners[1]
        mover.x=x-.38;mover.y=y
        score=m.score[1]
        m.tick(.1,{1:(1.,0.)})
        self.assertEqual(len(m.interaction_events),1)
        self.assertEqual(m.interaction_events[0]['kind'],'paint_fountain')
        self.assertGreaterEqual(m.score[1],score+4)
        m.tick(.1,{1:(0.,0.)})
        self.assertEqual(len(m.interaction_events),0)
        self.assertGreater(m.pad_cooldown[3,3],0)

    def test_speed_pad_grants_temporary_boost(self):
        doc=LevelDocument.blank(width=8,height=6)
        doc.paint(3,3,'speed_pad')
        m=Match(ArenaSpec.from_dict(doc.data))
        x,y=m.cell_center(3,3)
        m.runners[1].x=x-.3;m.runners[1].y=y
        m.tick(.1,{1:(1,0)})
        self.assertGreater(m.speed_left[1],2.)
        m.tick(.1,{1:(0,0)})
        self.assertLess(m.speed_left[1],2.7)

    def test_level_and_snapshots_serialized_for_lan(self):
        m=Match(read_level('prism_gardens.json'))
        wire=decode(encode({'type':'start','level':level_data(m.spec)}))
        self.assertEqual(ArenaSpec.from_dict(wire['level']).interactive_cells,m.spec.interactive_cells)
        new=Match(m.spec)
        cell=next(iter(m.pad_cooldown))
        m.pad_cooldown[cell]=3.5
        result=decode(encode({'type':'snapshot','state':m.snapshot()}))['state']
        apply_snapshot(new,result)
        self.assertAlmostEqual(new.pad_cooldown[cell],3.5)

    def test_untrusted_interactive_coordinates_are_strict(self):
        payload=LevelDocument.blank().data
        for bad in (True, 3.5, '3'):
            with self.subTest(value=bad):
                altered=dict(payload,interactive_cells=[{'x':bad,'y':3,'kind':'speed_pad'}])
                with self.assertRaises(ValueError):ArenaSpec.from_dict(altered)

    def test_fountain_cannot_be_spammed_at_zero_time(self):
        doc=LevelDocument.blank(width=8,height=6)
        doc.paint(3,3,'paint_fountain')
        m=Match(ArenaSpec.from_dict(doc.data))
        m._trigger_interactive((3,3),1)
        self.assertEqual(len(m.interaction_events),1)
        m._trigger_interactive((3,3),2)
        self.assertEqual(len(m.interaction_events),1)
        self.assertEqual(m.pad_cooldown[3,3],INTERACTIVE_COOLDOWNS['paint_fountain'])

    def test_malformed_network_device_timers_rejected(self):
        m=Match(read_level('prism_gardens.json'))
        snap=json.loads(json.dumps(m.snapshot()))
        cell=next(iter(m.pad_cooldown))
        snap['pad_cooldown'][f'{cell[0]},{cell[1]}']=99.
        with self.assertRaises(ValueError):apply_snapshot(m,snap)

    def test_three_modes_preserve_local_and_lan_implementation(self):
        app=(ROOT/'game/app.py').read_text(encoding='utf-8')
        self.assertIn('self.network_mode',app)
        self.assertIn("self.lobby.mode=='solo_ai'",app)
        self.assertIn("self.network_mode=='local'",app)
        self.assertIn('self.ai.step(',app)
        self.assertIn('self.net.send(',app)

    def test_3d_editor_tools_and_render_effects_are_connected(self):
        editor=(ROOT/'editor/scene3d.py').read_text(encoding='utf-8')
        arena=(ROOT/'game/territory/arena.py').read_text(encoding='utf-8')
        self.assertIn("'speed_pad'",editor)
        self.assertIn("'paint_fountain'",editor)
        self.assertIn('self._interactive_decorations()',arena)
        self.assertIn('self.world.trigger_interaction(', (ROOT/'game/app.py').read_text(encoding='utf-8'))

    def test_release_builder_runs_frozen_prism_and_ai_smoke(self):
        build=(ROOT/'tools/windows_builder.py').read_text(encoding='utf-8')
        main=(ROOT/'main.py').read_text(encoding='utf-8')
        self.assertIn('smoke_test_prism_theme(log)',build)
        self.assertIn('prism_gardens.json',build)
        self.assertIn("app.lobby.set_mode('solo_ai')",main)
        self.assertIn('3D device mesh is absent',main)
        self.assertIn('3D editor cannot place',main)

    def test_roadmap_contains_game_specific_milestones(self):
        roadmap=(ROOT/'doc/ROADMAP_FA.md').read_text(encoding='utf-8')
        for term in ('0.8.0','هوش مصنوعی','چشمهٔ رنگی','سکوی سرعت'):
            self.assertIn(term,roadmap)

if __name__=='__main__':unittest.main()
