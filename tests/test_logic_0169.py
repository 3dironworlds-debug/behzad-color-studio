"""Version 0.17.8: typed visual scripting, deterministic actions, LAN and editor safety."""
import json
import os
from copy import deepcopy
from pathlib import Path
import unittest
from dataclasses import replace
from game.logic.graph import VisualGraph, GraphNode, MAX_NODES, MAX_LINKS
from game.core.state import ArenaSpec, Match
from game.network.protocol import level_data, apply_snapshot, encode, MAX_FRAME
from editor.model import LevelDocument

ROOT=Path(__file__).resolve().parents[1]

def make_graph(*steps, enabled=True):
    nodes=[];links=[]
    for i,(kind,value,team) in enumerate(steps):
        nodes.append(GraphNode('n'+str(i),kind,60+175*i,80,float(value),team).to_dict())
        if i:links.append({'from':'n'+str(i-1),'to':'n'+str(i)})
    return dict(version=1,enabled=enabled,nodes=nodes,links=links)

def make_match(graph):
    data=LevelDocument.blank().data
    data['visual_logic']=graph
    return Match(ArenaSpec.from_dict(data))

class LogicEditorTests(unittest.TestCase):
    def test_old_maps_default_to_disabled_graph(self):
        for p in (ROOT/'levels').glob('*.json'):
            spec=ArenaSpec.from_dict(json.loads(p.read_text(encoding='utf-8')))
            if p.name!='logic_showcase.json':
                self.assertFalse(spec.visual_logic.enabled,p.name)
    def test_blank_has_no_active_nodes(self):
        doc=LevelDocument.blank()
        self.assertFalse(doc.data['visual_logic']['enabled'])
        self.assertEqual(doc.data['visual_logic']['nodes'],[])
    def test_graph_roundtrip_and_undo_redo(self):
        doc=LevelDocument.blank()
        new=make_graph(('on_start',0,0),('shield',6,1))
        self.assertTrue(doc.set_visual_logic(new))
        self.assertEqual(ArenaSpec.from_dict(doc.data).visual_logic.to_dict(),new)
        self.assertTrue(doc.undo());self.assertEqual(doc.data['visual_logic']['nodes'],[])
        self.assertTrue(doc.redo());self.assertEqual(doc.data['visual_logic'],new)
    def test_graph_validation_fails_atomically(self):
        doc=LevelDocument.blank();before=deepcopy(doc.data)
        g=make_graph(('on_start',0,0),('shield',2,1))
        g['links'].append({'from':'n1','to':'n0'})
        with self.assertRaises(ValueError):doc.set_visual_logic(g)
        self.assertEqual(doc.data,before)
    def test_invalid_schema_rejected(self):
        for bad in ({},[],{'version':2,'enabled':True,'nodes':[],'links':[]},
                    {'version':1,'enabled':1,'nodes':[],'links':[]},
                    {'version':1,'enabled':True,'nodes':[],'links':[], 'source':'exec()'}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):VisualGraph.from_dict(bad)
    def test_bad_node_rejected(self):
        cases=[('kind','python'),('id','../evil'),('x',1.0),('y',-3),
               ('value',float('nan')),('value',float('inf')),('team',True),('unknown','x')]
        for key,value in cases:
            g=make_graph(('on_start',0,0),('heal',5,1))
            g['nodes'][1][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):VisualGraph.from_dict(g)
    def test_nonstring_graph_link_ids_rejected_without_python_typeerror(self):
        g=make_graph(('on_start',0,0),('heal',5,1))
        g['links'][0]['from']=['n0']
        with self.assertRaises(ValueError):VisualGraph.from_dict(g)

    def test_finished_match_does_not_resurrect(self):
        m=make_match(make_graph(('on_grenade',0,0),('heal',100,1)))
        m.health[1]=0
        m.finished=True
        self.assertEqual(m.spec.visual_logic.dispatch(m,'on_grenade',player=1,cell=(2,2)),0)
        self.assertEqual(m.health[1],0)

    def test_cycle_is_rejected(self):
        g=make_graph(('on_start',0,0),('shield',2,1),('speed',2,1))
        g['links'].append({'from':'n2','to':'n1'})
        with self.assertRaisesRegex(ValueError,'Cycle'):VisualGraph.from_dict(g)
    def test_event_cannot_be_connected_as_target(self):
        g=make_graph(('on_start',0,0),('heal',4,1))
        g['links'].append({'from':'n1','to':'n0'})
        with self.assertRaises(ValueError):VisualGraph.from_dict(g)
    def test_limits_are_strict(self):
        g={'version':1,'enabled':True,'nodes':[GraphNode(f'n{i}','shield',value=1).to_dict()
            for i in range(MAX_NODES+1)],'links':[]}
        with self.assertRaises(ValueError):VisualGraph.from_dict(g)
        g=make_graph(('on_start',0,0),('heal',2,1))
        g['links']=g['links']*(MAX_LINKS+1)
        with self.assertRaises(ValueError):VisualGraph.from_dict(g)
    def test_no_event_no_action(self):
        m=make_match(make_graph(('heal',3,1)))
        m.health[1]=30;m.tick(.05)
        self.assertEqual(m.health[1],30)
    def test_start_grants_shield_once(self):
        m=make_match(make_graph(('on_start',0,0),('shield',4,1)))
        m.tick(.05);self.assertAlmostEqual(m.shield_left[1],4.)
        m.tick(.05);self.assertLess(m.shield_left[1],4.)
    def test_timer_triggers_exactly_once_at_threshold(self):
        m=make_match(make_graph(('on_time',.15,0),('heal',10,2)))
        m.health[2]=50
        for _ in range(2):m.tick(.05)
        self.assertEqual(m.health[2],50)
        m.tick(.05);self.assertEqual(m.health[2],60)
        for _ in range(10):m.tick(.05)
        self.assertEqual(m.health[2],60)
        self.assertEqual(m.graph_fired,{'n0'})
    def test_pause_prevents_clock_and_start_trigger(self):
        m=make_match(make_graph(('on_start',0,0),('heal',5,1)))
        m.health[1]=15;m.paused=True;m.tick(.05)
        self.assertEqual(m.health[1],15)
        m.paused=False;m.tick(.05);self.assertEqual(m.health[1],20)
    def test_capture_condition_and_heal(self):
        m=make_match(make_graph(('on_capture',0,0),('team_blue',0,0),('heal',12,0)))
        m.health[1]=50;m.health[2]=50
        m.tick(.1,{1:(0,1)})  # may not cross tile boundary immediately
        for _ in range(45):m.tick(.05,{1:(0,1)})
        self.assertGreater(m.health[1],50)
        self.assertEqual(m.health[2],50)
    def test_capture_action_preserves_scores(self):
        m=make_match(make_graph(('on_capture',0,0),('claim_neighbors',1,0)))
        # Starts on spawn, captures one new tile and graph paints neighbors.
        for _ in range(6):m.tick(.1,{1:(1,0)})
        self.assertGreater(m.score[1],2)
        self.assertEqual(m.score[1],sum(cell==1 for row in m.owner for cell in row))
        self.assertEqual(m.score[2],sum(cell==2 for row in m.owner for cell in row))
    def test_cannot_paint_obstacle(self):
        doc=LevelDocument.blank()
        doc.paint(2,5,'block')
        doc.set_visual_logic(make_graph(('on_capture',0,0),('claim_neighbors',1,0)))
        m=Match(ArenaSpec.from_dict(doc.data))
        for _ in range(8):m.tick(.1,{1:(1,0)})
        self.assertEqual(m.owner[5][2],0)
    def test_player_two_event_context(self):
        m=make_match(make_graph(('on_capture',0,0),('team_orange',0,0),('speed',3,0)))
        for _ in range(8):m.tick(.1,{2:(-1,0)})
        self.assertGreater(m.speed_left[2],0)
        self.assertEqual(m.speed_left[1],0)
    def test_grenade_event_heals_owner(self):
        m=make_match(make_graph(('on_grenade',0,0),('heal',25,0)))
        m.health[1]=50
        self.assertIsNotNone(m.throw_grenade(1))
        for _ in range(40):m.tick(.075)
        self.assertGreater(m.health[1],50)
    def test_color_bomb_capture_triggers_graph(self):
        m=make_match(make_graph(('on_capture',0,0),('heal',3,0)))
        m.health[1]=50
        self.assertIsNotNone(m.use_color_bomb(1))
        self.assertGreater(m.health[1],50)
    def test_disabled_graph_never_changes_match(self):
        m=make_match(make_graph(('on_start',0,0),('shield',5,1),enabled=False))
        m.tick(.1);self.assertEqual(m.shield_left[1],0)
    def test_lan_level_and_authoritative_snapshot(self):
        g=make_graph(('on_start',0,0),('shield',5,1))
        spec=ArenaSpec.from_dict(dict(LevelDocument.blank().data,visual_logic=g))
        host=Match(spec);guest=Match(ArenaSpec.from_dict(level_data(spec)))
        host.tick(.05)
        self.assertGreater(host.shield_left[1],0)
        payload=json.loads(encode({'type':'snapshot','snap':host.snapshot()}))['snap']
        apply_snapshot(guest,payload)
        self.assertEqual(guest.shield_left[1],host.shield_left[1])
        self.assertEqual(guest.spec.visual_logic.to_dict(),g)
    def test_tampered_network_fired_state_rejected_without_mutation(self):
        g=make_graph(('on_time',3,0),('heal',5,2))
        spec=ArenaSpec.from_dict(dict(LevelDocument.blank().data,visual_logic=g))
        host=Match(spec);guest=Match(spec)
        snap=json.loads(json.dumps(host.snapshot()))
        snap['graph_fired']=['../../bad']
        before=guest.snapshot()
        with self.assertRaises(ValueError):apply_snapshot(guest,snap)
        self.assertEqual(guest.snapshot(),before)
    def test_showcase_level_is_valid_and_bounded(self):
        p=ROOT/'levels'/'logic_showcase.json'
        level=json.loads(p.read_text(encoding='utf-8'))
        spec=ArenaSpec.from_dict(level)
        self.assertTrue(spec.visual_logic.enabled)
        self.assertLess(len(encode({'type':'level','level':level_data(spec)})),MAX_FRAME)
    def test_editor_and_builder_are_connected(self):
        s=(ROOT/'editor'/'studio.py').read_text(encoding='utf-8')
        assert 'open_logic_editor' in s and 'ویرایشگر بصری منطق بازی' in s
        builder=(ROOT/'tools'/'windows_builder.py').read_text(encoding='utf-8')
        self.assertIn('editor.logic_window',builder)
    @unittest.skipUnless(os.getenv('BCT_LOGIC_GUI_TEST')=='1','Requires Xvfb graphical display')
    def test_live_node_editor_uses_persian_raster_labels(self):
        import tkinter as tk
        from editor.studio import Studio
        from editor.logic_window import LogicWindow
        root=tk.Tk();root.withdraw()
        try:
            studio=Studio(root)
            win=LogicWindow(studio)
            win.add('on_capture');win.add('team_blue');win.add('heal')
            win._connect('n1','n2');win._connect('n2','n3')
            win.enabled.set(True)
            self.assertTrue(win.apply())
            self.assertEqual(len(studio.doc.data['visual_logic']['nodes']),3)
            self.assertTrue(win.canvas.find_all())
            win.win.update_idletasks()
            self.assertTrue(win.win.winfo_exists())
            win.win.destroy()
        finally:root.destroy()
