"""Regression gates for scene decoration transforms and layer management (0.16.0)."""
from __future__ import annotations
from copy import deepcopy
import json
import math
from pathlib import Path
import tempfile
import unittest
from editor.model import LevelDocument
from game.core.decor import DecorTransform, SceneLayer, parse_layers
from game.core.state import ArenaSpec
from game.network.protocol import decode, encode, level_data


class SceneAuthoringTests(unittest.TestCase):
    def make_doc(self):
        d=LevelDocument.blank()
        d.paint(2,2,'crystal')
        return d

    def test_old_decoration_maps_keep_original_visual_defaults(self):
        original=self.make_doc()
        spec=ArenaSpec.from_dict(original.data)
        self.assertEqual(spec.objects,((2,2,'crystal'),))
        self.assertEqual(spec.object_visuals[0],DecorTransform())

    def test_move_rotate_scale_and_height_are_saved_atomically(self):
        doc=self.make_doc()
        self.assertTrue(doc.set_decoration(2,2,offset=(.2,-.3,1.),yaw=75,scale=1.65))
        with tempfile.TemporaryDirectory() as directory:
            location=doc.save(Path(directory)/'stage.json')
            restored=LevelDocument.load(location)
            pose=ArenaSpec.from_dict(restored.data).object_visuals[0]
            self.assertEqual(pose.offset,(.2,-.3,1.))
            self.assertEqual(pose.yaw,75)
            self.assertEqual(pose.scale,1.65)
            self.assertEqual(restored.data['objects'][0]['transform']['yaw'],75)

    def test_undo_redo_works_for_visual_transform(self):
        doc=self.make_doc()
        doc.set_decoration(2,2,yaw=120)
        self.assertTrue(doc.undo())
        self.assertEqual(ArenaSpec.from_dict(doc.data).object_visuals[0].yaw,0)
        self.assertTrue(doc.redo())
        self.assertEqual(ArenaSpec.from_dict(doc.data).object_visuals[0].yaw,120)

    def test_moving_tile_keeps_object_properties(self):
        doc=self.make_doc()
        doc.set_decoration(2,2,scale=2.,yaw=-85.,offset=(.15,.4,.5))
        self.assertTrue(doc.move_decoration(2,2,4,5))
        self.assertEqual(doc.data['objects'][0]['x'],4)
        self.assertEqual(doc.data['objects'][0]['transform']['scale'],2.)
        self.assertEqual(ArenaSpec.from_dict(doc.data).objects,((4,5,'crystal'),))
        self.assertTrue(doc.undo())
        self.assertEqual(doc.data['objects'][0]['x'],2)

    def test_collision_and_occupied_tiles_are_rejected(self):
        doc=self.make_doc()
        doc.paint(3,3,'crate')
        doc.paint(7,7,'block')
        for x,y in ((3,3),(7,7),(-1,0),(100,100)):
            with self.assertRaises(ValueError):doc.move_decoration(2,2,x,y)

    def test_existing_transform_survives_painting_elsewhere(self):
        doc=self.make_doc()
        doc.set_decoration(2,2,scale=2.5)
        doc.paint(4,4,'crate')
        doc.paint(5,5,'column')
        self.assertEqual(next(o for o in doc.data['objects'] if o['x']==2)['transform']['scale'],2.5)

    def test_replacing_decor_resets_pose_explicitly(self):
        doc=self.make_doc()
        doc.set_decoration(2,2,yaw=35)
        doc.paint(2,2,'crate')
        self.assertNotIn('transform',doc.data['objects'][0])

    def test_layer_create_assign_lock_hide_rename_delete(self):
        doc=self.make_doc()
        doc.add_layer('درختان')
        doc.set_decoration(2,2,layer='درختان')
        doc.set_layer('درختان',visible=False,locked=True)
        with self.assertRaises(ValueError):doc.set_decoration(2,2,scale=1.4)
        with self.assertRaises(ValueError):doc.paint(2,2,'clear_decor')
        doc.set_layer('درختان',locked=False,rename='سنگ‌ها')
        pose=ArenaSpec.from_dict(doc.data).object_visuals[0]
        self.assertEqual(pose.layer,'سنگ‌ها')
        self.assertFalse(next(l for l in parse_layers(doc.data['scene_layers']) if l.name=='سنگ‌ها').visible)
        with self.assertRaises(ValueError):doc.remove_layer('سنگ‌ها')
        doc.set_decoration(2,2,layer='دکور')
        doc.remove_layer('سنگ‌ها')
        self.assertNotIn('سنگ‌ها',[l.name for l in parse_layers(doc.data['scene_layers'])])

    def test_default_layer_cannot_be_deleted(self):
        with self.assertRaises(ValueError):self.make_doc().remove_layer('دکور')

    def test_invalid_transform_values_are_rejected_and_not_committed(self):
        doc=self.make_doc()
        before=deepcopy(doc.data)
        invalid=[dict(offset=(float('nan'),0,0)),dict(offset=(20,0,0)),
                 dict(offset=(0,0,9)),dict(scale=0),dict(scale=float('inf')),
                 dict(yaw=361),dict(layer='missing')]
        for kwargs in invalid:
            with self.assertRaises(ValueError):doc.set_decoration(2,2,**kwargs)
            self.assertEqual(doc.data,before)

    def test_network_map_carries_transforms_and_layers(self):
        doc=self.make_doc()
        doc.add_layer('محیط ۲')
        doc.set_decoration(2,2,layer='محیط ۲',yaw=70,scale=2,offset=(.15,0,.75))
        doc.set_layer('محیط ۲',visible=False)
        spec=ArenaSpec.from_dict(doc.data)
        encoded=decode(encode({'type':'start','level':level_data(spec)}))['level']
        peer=ArenaSpec.from_dict(encoded)
        self.assertEqual(peer.objects,spec.objects)
        self.assertEqual(peer.object_visuals,spec.object_visuals)
        self.assertEqual(peer.scene_layers,spec.scene_layers)
        self.assertEqual(len(peer.blocked),len(spec.blocked))

    def test_old_maps_and_gameplay_rules_do_not_depend_on_editor_layers(self):
        doc=self.make_doc()
        spec1=ArenaSpec.from_dict(doc.data)
        doc.set_decoration(2,2,yaw=40,scale=2)
        doc.set_layer('دکور',visible=False)
        spec2=ArenaSpec.from_dict(doc.data)
        self.assertEqual(spec1.objects,spec2.objects)
        self.assertEqual(spec1.spawns,spec2.spawns)
        self.assertEqual(spec1.blocked,spec2.blocked)

    def test_scene3d_panel_and_gizmos_are_included_in_source(self):
        source=(Path(__file__).resolve().parents[1]/'editor'/'scene3d.py').read_text(encoding='utf-8')
        for name in ('_build_gizmo','_build_panel','_drag_preview','_update_object_preview',
                     'choose_object','assign_selected_layer','toggle_layer','_sync_scene_visibility'):
            self.assertIn('def '+name+'(',source)

    def test_visual_rendering_uses_one_parent_transform_per_prop(self):
        source=(Path(__file__).resolve().parents[1]/'game'/'territory'/'arena.py').read_text(encoding='utf-8')
        self.assertIn('self.editor_object_nodes[(col,row)]=parent',source)
        self.assertIn('parent.setH(pose.yaw)',source)
        self.assertIn('parent.setScale(pose.scale)',source)

    def test_paint_on_new_custom_layer(self):
        doc=self.make_doc()
        doc.add_layer('ویژه')
        doc.paint(5,4,'column',layer='ویژه')
        spec=ArenaSpec.from_dict(doc.data)
        self.assertEqual(spec.object_visuals[1].layer,'ویژه')


if __name__=='__main__':unittest.main()
