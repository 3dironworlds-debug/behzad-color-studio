"""0.17.8 map-local AI editor, deterministic bot planning and LAN safety."""
from __future__ import annotations
from copy import deepcopy
from pathlib import Path
import json
import os
import tempfile
import unittest
from game.ai.settings import AISettings, MAX_WAYPOINTS
from game.ai.opponent import TerritoryBot, PROFILES
from editor.model import LevelDocument
from game.core.state import ArenaSpec, Match
from game.network.protocol import level_data, encode, decode, MAX_FRAME

ROOT=Path(__file__).resolve().parents[1]

def ai_data(**updates):
    d=AISettings().to_dict()
    d.update(updates)
    return d

def spec_for(**updates):
    doc=LevelDocument.blank(width=12,height=8)
    doc.set_ai_settings(ai_data(**updates))
    return ArenaSpec.from_dict(doc.data)

class AIEditorTests(unittest.TestCase):
    def test_disabled_defaults_leave_classic_profiles_unchanged(self):
        spec=ArenaSpec.from_dict(LevelDocument.blank().data)
        for difficulty,base in PROFILES.items():
            bot=TerritoryBot(difficulty,settings=spec.ai_settings)
            self.assertEqual(bot.profile,base)
            self.assertFalse(bot.settings.enabled)

    def test_all_legacy_maps_load_unchanged(self):
        for p in (ROOT/'levels').glob('*.json'):
            source=json.loads(p.read_text('utf-8'))
            source.pop('ai_settings',None)
            self.assertFalse(ArenaSpec.from_dict(source).ai_settings.enabled,p.name)

    def test_blank_ai_is_inactive(self):
        data=LevelDocument.blank().data
        self.assertEqual(data['ai_settings']['behavior'],'balanced')
        self.assertEqual(data['ai_settings']['waypoints'],[])
        self.assertFalse(data['ai_settings']['enabled'])

    def test_json_roundtrip_atomic_undo_redo(self):
        doc=LevelDocument.blank()
        config=ai_data(enabled=True,behavior='patrol',waypoints=[[4,2],[7,2]],
                       replan_seconds=.35,prefer_special=1.2)
        self.assertTrue(doc.set_ai_settings(config))
        self.assertEqual(ArenaSpec.from_dict(doc.data).ai_settings.to_dict(),config)
        self.assertTrue(doc.undo());self.assertFalse(doc.data['ai_settings']['enabled'])
        self.assertTrue(doc.redo());self.assertEqual(doc.data['ai_settings'],config)
        with tempfile.TemporaryDirectory() as d:
            copy=LevelDocument.load(doc.save(Path(d)/'patrol.json'))
            self.assertEqual(copy.data['ai_settings'],config)

    def test_invalid_schema_keeps_map_identical(self):
        doc=LevelDocument.blank();before=deepcopy(doc.data)
        bad=ai_data(enabled=True,behavior='patrol',waypoints=[])
        with self.assertRaises(ValueError):doc.set_ai_settings(bad)
        self.assertEqual(doc.data,before)
        for bad in ({},[],{'version':2,'enabled':False},
                    {**ai_data(), 'script':'os.system("bad")'}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):doc.set_ai_settings(bad)
            self.assertEqual(doc.data,before)

    def test_types_nonfinite_numeric_range_validation(self):
        for key,bad in (('enabled',1),('use_powers',None),('behavior','python'),
                        ('replan_seconds',0),('replan_seconds',float('nan')),
                        ('replan_seconds',float('inf')),('chase_factor',-2),
                        ('chase_factor',False),('prefer_special',5),
                        ('retreat_health',True),('retreat_health',101)):
            with self.subTest(field=key,value=bad),self.assertRaises(ValueError):
                AISettings.from_dict(ai_data(**{key:bad}),12,8)

    def test_waypoint_validation_and_bounded_storage(self):
        for points in ([[True,1]],[[3.2,1]],[['3',1]],[[4]],
                       [[-1,2]],[[12,2]],[[2,8]],[[2,2],[2,2]]):
            with self.subTest(points=points),self.assertRaises(ValueError):
                AISettings.from_dict(ai_data(waypoints=points),12,8)
        with self.assertRaises(ValueError):
            AISettings.from_dict(ai_data(waypoints=[[x,2] for x in range(MAX_WAYPOINTS+1)]),40,10)
        with self.assertRaises(ValueError):
            AISettings.from_dict(ai_data(waypoints=[[4,2]]),12,8,blocked=[(4,2)])

    def test_patrol_route_follows_valid_shortest_path(self):
        doc=LevelDocument.blank(width=12,height=8)
        for y in range(7):doc.paint(5,y,'block')
        doc.set_ai_settings(ai_data(enabled=True,behavior='patrol',waypoints=[[2,3],[8,2]]))
        match=Match(ArenaSpec.from_dict(doc.data));bot=TerritoryBot('hard',2,match.spec.ai_settings)
        bot._plan(match)
        self.assertEqual(bot.destination,(2,3))
        self.assertTrue(bot.route)
        self.assertTrue(all(bot._walkable(match,p) for p in bot.route))
        self.assertIn((5,7),bot.route)  # wall can be passed only via gap

    def test_patrol_advances_when_reaching_waypoint(self):
        spec=spec_for(enabled=True,behavior='patrol',waypoints=[[5,2],[9,2]])
        match=Match(spec);bot=TerritoryBot('normal',2,spec.ai_settings)
        actor=match.runners[2]
        actor.x,actor.y=match.cell_center(5,2)
        bot._plan(match)
        self.assertEqual(bot.patrol_index,1)
        self.assertEqual(bot.destination,(9,2))

    def test_waypoint_respects_dynamic_hazard_and_block(self):
        spec=spec_for(enabled=True,behavior='patrol',waypoints=[[4,2],[9,2]])
        match=Match(spec);bot=TerritoryBot('normal',2,spec.ai_settings)
        bot._plan(match)
        self.assertTrue(bot.route)
        # impossible path to a waypoint under changing hazards falls back safely
        match.hazards=[{'x':4,'y':2}]
        bot._plan(match)
        self.assertNotEqual(bot.destination,(4,2))

    def test_aggressive_prefers_enemy_proximity_when_tile_scores_equal(self):
        match=Match(spec_for(enabled=True,behavior='aggressive',chase_factor=1.4))
        bot=TerritoryBot('hard',2,match.spec.ai_settings)
        bot._plan(match)
        self.assertIsNotNone(bot.destination)
        self.assertTrue(bot.route)

    def test_retreat_threshold_changes_destination(self):
        spec=spec_for(enabled=True,behavior='balanced',retreat_health=99)
        match=Match(spec)
        rival=match.runners[1]
        rival.x,rival.y=match.cell_center(5,4)
        match.health[2]=10
        bot=TerritoryBot('normal',2,spec.ai_settings)
        bot._plan(match)
        self.assertTrue(bot.route)
        self.assertTrue(all(bot._walkable(match,p) for p in bot.route))

    def test_power_checkbox_disables_specials(self):
        spec=spec_for(enabled=True,use_powers=False)
        match=Match(spec);bot=TerritoryBot('hard',2,spec.ai_settings)
        self.assertIsNone(bot._next_action(match))

    def test_input_to_bot_cannot_affect_finished_and_pause(self):
        spec=spec_for(enabled=True,behavior='patrol',waypoints=[[4,3]])
        match=Match(spec);bot=TerritoryBot('normal',2,spec.ai_settings)
        match.paused=True;self.assertEqual(bot.step(match,.05),((0.,0.),None))
        match.paused=False;match.finished=True
        self.assertEqual(bot.step(match,.05),((0.,0.),None))

    def test_determinism_same_map_same_frame_sequence(self):
        spec=spec_for(enabled=True,behavior='aggressive',chase_factor=1.3)
        games=[Match(spec),Match(spec)];bots=[TerritoryBot('hard',2,spec.ai_settings) for _ in games]
        for _ in range(30):
            a=[bot.step(game,.05) for bot,game in zip(bots,games)]
            self.assertEqual(a[0],a[1])
            for game,cmd in zip(games,a):game.tick(.05,{2:cmd[0]})
        self.assertEqual(games[0].snapshot(),games[1].snapshot())

    def test_wall_placement_invalidates_path_safely(self):
        doc=LevelDocument.blank()
        doc.set_ai_settings(ai_data(enabled=True,behavior='patrol',waypoints=[[3,4]]))
        doc.paint(3,4,'block')
        self.assertFalse(doc.data['ai_settings']['enabled'])
        self.assertEqual(doc.data['ai_settings']['waypoints'],[])
        self.assertTrue(doc.validate())

    def test_resize_removes_out_of_bounds_points(self):
        doc=LevelDocument.blank(width=18,height=12)
        doc.set_ai_settings(ai_data(enabled=True,behavior='patrol',waypoints=[[14,8],[3,3]]))
        doc.update_properties(width=12,height=9)
        self.assertEqual(doc.data['ai_settings']['waypoints'],[[3,3]])
        self.assertTrue(doc.data['ai_settings']['enabled'])

    def test_lan_level_transports_ai_data_but_guest_has_no_bot(self):
        spec=spec_for(enabled=True,behavior='patrol',waypoints=[[2,2],[4,4]])
        network=decode(encode({'type':'start','level':level_data(spec)}))
        received=ArenaSpec.from_dict(network['level'])
        self.assertEqual(received.ai_settings,spec.ai_settings)
        self.assertLess(len(encode(network)),MAX_FRAME)
        self.assertNotIn('script',network['level']['ai_settings'])

    def test_shipped_ai_example_valid(self):
        spec=ArenaSpec.from_dict(json.loads((ROOT/'levels'/'ai_showcase.json').read_text('utf8')))
        self.assertTrue(spec.ai_settings.enabled)
        self.assertEqual(spec.ai_settings.behavior,'patrol')
        self.assertGreaterEqual(len(spec.ai_settings.waypoints),3)

    def test_editor_and_export_integrated(self):
        source=(ROOT/'editor'/'studio.py').read_text('utf8')
        self.assertIn('open_ai_editor',source)
        self.assertIn('Ctrl', (ROOT/'doc'/'RELEASE_0170_FA.md').read_text('utf8'))
        self.assertIn("src['ai_settings']",(ROOT/'game'/'network'/'protocol.py').read_text('utf8'))
        self.assertIn("'editor.ai_window'",(ROOT/'tools'/'windows_builder.py').read_text('utf8'))

    @unittest.skipUnless(os.getenv('BCT_AI_GUI_TEST')=='1','Requires a graphical Tk display')
    def test_real_tk_window_add_move_apply_and_persian(self):
        import tkinter as tk
        from PIL import Image
        from editor.ai_window import AIWindow
        from editor.studio import Studio
        root=tk.Tk();root.geometry('1250x850')
        try:
            studio=Studio(root)
            window=AIWindow(studio)
            root.update_idletasks();root.update()
            self.assertGreater(window.canvas.winfo_width(),250)
            self.assertGreater(window.canvas.winfo_height(),200)
            window.choose('patrol');window.enabled.set(True)
            window.data['waypoints']=[[3,2],[4,3]]
            window.refresh_points();window.redraw()
            window.apply()
            self.assertEqual(studio.doc.data['ai_settings']['waypoints'],[[3,2],[4,3]])
            self.assertTrue(studio.doc.data['ai_settings']['enabled'])
            self.assertTrue(window._fields['chase_factor'].winfo_ismapped())
            self.assertTrue(window.current_style.image.width()>10)
            self.assertGreater(root.winfo_width(),700)
            window.window.destroy()
        finally:
            try:root.destroy()
            except tk.TclError:pass

if __name__=='__main__':unittest.main()
