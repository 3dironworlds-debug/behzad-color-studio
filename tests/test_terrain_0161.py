"""Regression gates for exterior-only terrain authoring, v0.16.1."""
from __future__ import annotations
from copy import deepcopy
import json
import math
from pathlib import Path
import tempfile
import unittest

from editor.model import LevelDocument
from game.core.state import ArenaSpec, Match
from game.network.protocol import level_data, encode, decode, MAX_FRAME
from game.territory.terrain import (TerrainSettings, TerrainCell,
    exterior_cell, terrain_world_cell, resize_terrain, BORDER, MIN_HEIGHT, MAX_HEIGHT)

ROOT=Path(__file__).resolve().parents[1]


class TerrainAuthoringTests(unittest.TestCase):
    def setUp(self):
        self.doc=LevelDocument.blank(14,10)

    def test_legacy_json_has_no_terrain_and_identical_gameplay(self):
        level=LevelDocument.load(ROOT/'levels'/'island01.json')
        spec=ArenaSpec.from_dict(level.data)
        self.assertFalse(spec.terrain.enabled)
        self.assertEqual(spec.terrain.cells,())
        self.assertEqual(Match(spec).playable_tiles,spec.width*spec.height-len(spec.blocked))

    def test_default_blank_disables_terrain_to_keep_old_look(self):
        self.assertFalse(ArenaSpec.from_dict(self.doc.data).terrain.enabled)
        self.assertEqual(self.doc.data['terrain'],{'enabled':False,'cells':[]})

    def test_raise_and_lower_work_and_are_undoable(self):
        self.assertTrue(self.doc.terrain_brush(-3,-3,'raise',radius=0,strength=.5))
        spec=ArenaSpec.from_dict(self.doc.data)
        self.assertEqual(spec.terrain.lookup()[(-3,-3)].height,.5)
        self.assertTrue(self.doc.terrain_brush(-3,-3,'lower',radius=0,strength=.25))
        self.assertEqual(ArenaSpec.from_dict(self.doc.data).terrain.lookup()[(-3,-3)].height,.25)
        self.assertTrue(self.doc.undo())
        self.assertEqual(ArenaSpec.from_dict(self.doc.data).terrain.lookup()[(-3,-3)].height,.5)
        self.assertTrue(self.doc.redo())
        self.assertEqual(ArenaSpec.from_dict(self.doc.data).terrain.lookup()[(-3,-3)].height,.25)

    def test_smooth_brush_reduces_peak_using_old_snapshot(self):
        self.doc.terrain_brush(-3,-3,'raise',radius=0,strength=1.5)
        before=ArenaSpec.from_dict(self.doc.data).terrain.lookup()[(-3,-3)].height
        self.doc.terrain_brush(-3,-3,'smooth',radius=0,strength=.75)
        after=ArenaSpec.from_dict(self.doc.data).terrain.lookup()[(-3,-3)].height
        self.assertLess(after,before)
        self.assertGreater(after,0.)

    def test_flatten_reset_and_default_sparse_encoding(self):
        self.doc.terrain_brush(-3,-3,'raise',radius=0,strength=1.5)
        self.doc.terrain_brush(-3,-3,'flatten',radius=0,strength=1.5)
        self.assertNotIn((-3,-3),ArenaSpec.from_dict(self.doc.data).terrain.lookup())
        self.doc.terrain_brush(-3,-3,'rock',radius=0)
        self.doc.terrain_brush(-3,-3,'reset',radius=0,strength=1.5)
        self.assertEqual(ArenaSpec.from_dict(self.doc.data).terrain.cells,())

    def test_surfaces_paint_and_water_carves_below_base(self):
        for col, surface in zip((-4,-3,-2,-1),( 'grass','rock','sand','road')):
            self.doc.terrain_brush(col,-3,surface,radius=0)
        self.doc.terrain_brush(-2,-2,'water',radius=0)
        spec=ArenaSpec.from_dict(self.doc.data)
        self.assertLessEqual(spec.terrain.lookup()[(-2,-2)].height,-.45)
        self.assertEqual(spec.terrain.lookup()[(-3,-3)].surface,'rock')
        self.assertEqual(spec.terrain.lookup()[(-1,-3)].surface,'road')

    def test_radius_never_paints_gameplay_cells(self):
        self.doc.terrain_brush(-1,5,'raise',radius=3,strength=1.0)
        spec=ArenaSpec.from_dict(self.doc.data)
        self.assertTrue(all(exterior_cell(c.x,c.y,spec.width,spec.height) for c in spec.terrain.cells))
        self.assertEqual(spec.spawns,((1,5),(12,5)))
        self.assertEqual(spec.blocked,())
        self.assertEqual(Match(spec).playable_tiles,14*10)
        self.assertTrue(all(c.height<=.4 for c in spec.terrain.cells if c.x == -1))

    def test_exterior_rejects_inside_map_and_out_of_ring(self):
        for cell in ((0,0),(7,5),(13,9),(-5,2),(14,14),(1,-5)):
            with self.subTest(cell=cell),self.assertRaises(ValueError):
                self.doc.terrain_brush(*cell,'raise')

    def test_invalid_radius_strength_and_tool_do_not_mutate(self):
        old=deepcopy(self.doc.data)
        for tool,radius,strength in (('raise',-1,.5),('raise',4,.5),
                       ('raise',True,.5),('raise',1,float('nan')),
                       ('raise',1,float('inf')),('raise',1,2.),('throw',1,.5)):
            with self.subTest(tool=tool,radius=radius,strength=strength),self.assertRaises(ValueError):
                self.doc.terrain_brush(-3,-3,tool,radius,strength)
            self.assertEqual(self.doc.data,old)

    def test_unsafe_terrain_fields_rejected(self):
        doc=deepcopy(self.doc.data)
        doc['terrain']={'enabled':True,'cells':[
            {'x':1,'y':1,'height':.3,'surface':'grass'}]}
        with self.assertRaises(ValueError):ArenaSpec.from_dict(doc)
        doc['terrain']['cells'][0].update(x=-3,y=-3,height=9)
        with self.assertRaises(ValueError):ArenaSpec.from_dict(doc)
        doc['terrain']['cells'][0]['height']=float('nan')
        with self.assertRaises(ValueError):ArenaSpec.from_dict(doc)
        doc['terrain']['cells'][0].update(height=1,surface='lava')
        with self.assertRaises(ValueError):ArenaSpec.from_dict(doc)

    def test_duplicate_and_boolean_values_are_rejected(self):
        doc=deepcopy(self.doc.data)
        cell={'x':-3,'y':-3,'height':.5,'surface':'grass'}
        doc['terrain']={'enabled':True,'cells':[cell,cell]}
        with self.assertRaises(ValueError):ArenaSpec.from_dict(doc)
        doc['terrain']['cells']=[cell]
        doc['terrain']['enabled']=1
        with self.assertRaises(ValueError):ArenaSpec.from_dict(doc)
        doc['terrain']['enabled']=True
        doc['terrain']['cells'][0]['height']=True
        with self.assertRaises(ValueError):ArenaSpec.from_dict(doc)

    def test_toggle_visibility_preserves_authored_cells(self):
        self.doc.terrain_brush(-2,-2,'rock',radius=0)
        self.doc.set_terrain_enabled(False)
        self.assertFalse(ArenaSpec.from_dict(self.doc.data).terrain.enabled)
        self.doc.set_terrain_enabled(True)
        self.assertEqual(ArenaSpec.from_dict(self.doc.data).terrain.lookup()[(-2,-2)].surface,'rock')
        with self.assertRaises(ValueError):self.doc.set_terrain_enabled(1)

    def test_save_reload_retains_height_surface_and_undo_redo(self):
        self.doc.terrain_brush(-3,-3,'raise',radius=0,strength=1.5)
        self.doc.terrain_brush(-3,-3,'sand',radius=0)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'map.json'
            self.doc.save(path)
            reread=LevelDocument.load(path)
            self.assertEqual(reread.data['terrain'],self.doc.data['terrain'])
            self.assertFalse(reread.dirty)
            self.assertEqual(reread.data['terrain']['cells'][0]['height'],1.5)

    def test_resize_keeps_valid_exterior_and_drops_overlaps(self):
        self.doc.terrain_brush(14,1,'rock',radius=0)
        self.doc.terrain_brush(-3,3,'raise',radius=0)
        self.doc.update_properties(width=16)
        spec=ArenaSpec.from_dict(self.doc.data)
        self.assertNotIn((14,1),spec.terrain.lookup())
        self.assertIn((-3,3),spec.terrain.lookup())
        self.doc.update_properties(width=12)
        self.assertTrue(all(exterior_cell(c.x,c.y,12,10)
                            for c in ArenaSpec.from_dict(self.doc.data).terrain.cells))

    def test_world_grid_pick_and_bounds(self):
        w,h,t=14,10,1.9
        self.assertEqual(terrain_world_cell((-2-(w-1)/2)*t,(-3-(h-1)/2)*t,w,h,t),(-2,-3))
        self.assertIsNone(terrain_world_cell(0.,0.,w,h,t))
        self.assertIsNone(terrain_world_cell(999.,999.,w,h,t))
        self.assertIsNone(terrain_world_cell(float('nan'),0.,w,h,t))

    def test_lan_roundtrip_never_loses_terrain_or_main_rules(self):
        self.doc.paint(2,2,'crystal')
        self.doc.terrain_brush(-3,-3,'raise',radius=0,strength=1.4)
        self.doc.terrain_brush(-3,-3,'rock',radius=0)
        original=ArenaSpec.from_dict(self.doc.data)
        wire=decode(encode({'type':'start','level':level_data(original)}))['level']
        other=ArenaSpec.from_dict(wire)
        self.assertEqual(other.terrain,original.terrain)
        self.assertEqual(other.objects,original.objects)
        self.assertEqual(other.blocked,original.blocked)
        self.assertEqual(other.spawns,original.spawns)
        self.assertEqual(other.grenade,original.grenade)
        self.assertEqual(other.match_rules,original.match_rules)

    def test_dense_ring_with_max_dimensions_under_network_frame_cap(self):
        doc=LevelDocument.blank(40,40)
        cells=[TerrainCell(x,y,1.1,'rock').to_dict()
               for y in range(-BORDER,40+BORDER)
               for x in range(-BORDER,40+BORDER)
               if exterior_cell(x,y,40,40) and not (-1<=x<=40 and -1<=y<=40)]
        doc.data['terrain']={'enabled':True,'cells':cells}
        doc.validate()
        payload=encode({'type':'start','level':level_data(ArenaSpec.from_dict(doc.data))})
        self.assertLess(len(payload),MAX_FRAME)

    def test_existing_assets_not_required_by_terrain_algorithm(self):
        # Pure data algorithm remains usable on machines without Panda3D installed.
        from game.territory import terrain
        self.assertNotIn('from panda3d',Path(terrain.__file__).read_text(encoding='utf-8').lower())

    def test_renderer_and_two_editors_integrated(self):
        arena=(ROOT/'game/territory/arena.py').read_text(encoding='utf-8')
        scene=(ROOT/'editor/scene3d.py').read_text(encoding='utf-8')
        studio=(ROOT/'editor/studio.py').read_text(encoding='utf-8')
        main=(ROOT/'main.py').read_text(encoding='utf-8')
        self.assertIn('self.terrain_mesh=create_terrain_mesh',arena)
        for mark in ('def mouse_terrain_cell(', 'def terrain_cell_paint(',
                     'def _build_terrain_panel(',"'h',lambda:self.set_mode('terrain')"):
            self.assertIn(mark,scene)
        self.assertIn('self.open_terrain_editor',studio)
        self.assertIn('3D terrain height brush was not applied',main)

    def test_new_showcase_has_all_five_surface_types(self):
        path=ROOT/'levels'/'terrain_showcase.json'
        doc=LevelDocument.load(path)
        spec=ArenaSpec.from_dict(doc.data)
        self.assertTrue(spec.terrain.enabled)
        self.assertTrue(set(c.surface for c in spec.terrain.cells).issuperset(
            {'grass','rock','sand','road','water'}))
        self.assertTrue(any(c.height>1.0 for c in spec.terrain.cells))
        self.assertEqual(spec.spawns,ArenaSpec.from_dict(LevelDocument.load(
            ROOT/'levels'/'scene_authoring_showcase.json').data).spawns)


if __name__=='__main__':unittest.main()
