"""Material Editor 0.16.5: validation, rendering wiring, LAN and UI regression."""
from __future__ import annotations
import json
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock

from editor.model import LevelDocument
from game.core.state import ArenaSpec, Match
from game.network.protocol import level_data, encode, MAX_FRAME
from game.territory.material_settings import (MaterialLibrary, MaterialStyle,
                                  SLOTS, TEXTURES, SHADERS, rgb)

ROOT=Path(__file__).resolve().parents[1]


class MaterialEditorTests(unittest.TestCase):
    def setUp(self):
        self.doc=LevelDocument.blank()

    def test_defaults_no_overrides_in_new_map(self):
        self.assertEqual(self.doc.data['materials']['slots'],{})
        self.assertIsNone(ArenaSpec.from_dict(self.doc.data).materials.get('deck'))

    def test_old_maps_do_not_gain_visual_overrides(self):
        for name in ('island01','neon_city','storm_arena'):
            data=json.loads((ROOT/'levels'/f'{name}.json').read_text(encoding='utf-8'))
            self.assertEqual(ArenaSpec.from_dict(data).materials,MaterialLibrary())

    def test_all_slots_support_validated_independent_profiles(self):
        for index,key in enumerate(SLOTS):
            self.doc.set_material(key,{'tint':f'#{index*11:02X}30AA','texture':TEXTURES[index%len(TEXTURES)]})
        spec=ArenaSpec.from_dict(self.doc.data)
        self.assertEqual(len(spec.materials.slots),len(SLOTS))
        for i,name in enumerate(SLOTS):
            self.assertEqual(spec.materials.get(name).texture,TEXTURES[i%len(TEXTURES)])

    def test_invalid_color_rejected_and_original_unchanged(self):
        original=json.dumps(self.doc.data,sort_keys=True)
        for invalid in ('red','FFFFFF','#FFFF','#1234567','#ff00zz',22,None):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):self.doc.set_material('deck',{'tint':invalid})
                self.assertEqual(json.dumps(self.doc.data,sort_keys=True),original)

    def test_invalid_number_nan_infinite_bool_rejected(self):
        for key,bad in [('metallic',float('nan')),('glow',float('inf')),
                        ('opacity',True),('roughness',0.),('opacity',.2),
                        ('glow',10),('metallic',-1)]:
            with self.subTest(key=key,bad=bad):
                with self.assertRaises(ValueError):self.doc.set_material('deck',{key:bad})
        self.assertFalse(self.doc.dirty)

    def test_rejects_unknown_slot_texture_and_shader(self):
        for slot,style in (('actor_blue',{}),('deck',{'texture':'../../etc/passwd'}),
                           ('crate',{'shader':'import os'}),('deck',{'intruder':1})):
            with self.subTest(slot=slot,style=style),self.assertRaises(ValueError):
                self.doc.set_material(slot,style)

    def test_rejects_untrusted_library_schema(self):
        for data in ([],{'version':2}, {'slots':{'actor':{}}},
                     {'slots':{'deck':{'glow':float('nan')}}},
                     {'slots':[]},{'extra':'bad'}, {'version':True}):
            with self.subTest(data=data),self.assertRaises(ValueError):MaterialLibrary.from_dict(data)

    def test_updates_are_atomic_undoable_and_resettable(self):
        self.assertTrue(self.doc.set_material('crystal',{'shader':'emissive','glow':1.35}))
        self.assertFalse(self.doc.set_material('crystal',{'shader':'emissive','glow':1.35}))
        self.assertTrue(self.doc.undo())
        self.assertIsNone(ArenaSpec.from_dict(self.doc.data).materials.get('crystal'))
        self.assertTrue(self.doc.redo())
        self.assertEqual(ArenaSpec.from_dict(self.doc.data).materials.get('crystal').glow,1.35)
        self.doc.set_material('crystal',None)
        self.assertIsNone(ArenaSpec.from_dict(self.doc.data).materials.get('crystal'))

    def test_all_supported_textures_are_bundled(self):
        from PIL import Image
        for texture in TEXTURES[1:]:
            path=ROOT/'assets'/'textures'/'materials'/f'{texture}.png'
            self.assertTrue(path.is_file())
            with Image.open(path) as im:
                self.assertEqual(im.size,(96,96));im.verify()

    def test_save_load_roundtrip_preserves_water_and_terrain(self):
        self.doc.set_material('deck',{'texture':'grid','roughness':.22,'metallic':.81})
        self.doc.set_material('terrain_grass',{'texture':'stone','tint':'#32AA45'})
        self.doc.update_properties(water_enabled=False)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'persian_material.json'
            self.doc.save(path)
            loaded=LevelDocument.load(path)
            self.assertEqual(loaded.data,self.doc.data)
            self.assertFalse(loaded.data['water_enabled'])
            self.assertEqual(loaded.data['materials']['version'],1)

    def test_network_host_guest_materials_roundtrip(self):
        self.doc.set_material('terrain_rock',{'texture':'stone','glow_color':'#FE1D53','glow':.75})
        self.doc.set_material('crate',{'opacity':.6,'shader':'unlit'})
        spec=ArenaSpec.from_dict(self.doc.data)
        payload=level_data(spec)
        self.assertLess(len(encode({'type':'level','data':payload})),MAX_FRAME)
        guest=ArenaSpec.from_dict(json.loads(json.dumps(payload)))
        self.assertEqual(spec.materials,guest.materials)
        self.assertEqual(spec.terrain,guest.terrain)
        self.assertEqual(Match(spec).score,Match(guest).score)

    def test_existing_scoring_and_ai_independent_of_materials(self):
        original=Match(ArenaSpec.from_dict(self.doc.data))
        self.doc.set_material('deck',{'shader':'emissive','glow':2.,'opacity':.65})
        modified=Match(ArenaSpec.from_dict(self.doc.data))
        self.assertEqual(original.score,modified.score)
        self.assertEqual(original.runners[1].x,modified.runners[1].x)
        self.assertEqual(original.blocked,modified.blocked)

    def test_preview_responds_to_tint_and_texture(self):
        from editor.material_window import preview_art
        baseline=preview_art(MaterialStyle(),'none')
        tinted=preview_art(MaterialStyle.from_dict({'tint':'#FF3311','texture':'grid'}),'grid')
        self.assertNotEqual(baseline.getpixel((175,108)),tinted.getpixel((175,108)))

    def test_shader_preview_modes_produce_distinct_appearance(self):
        from editor.material_window import preview_art
        lit=preview_art(MaterialStyle(shader='lit'),'none')
        unlit=preview_art(MaterialStyle(shader='unlit'),'none')
        emissive=preview_art(MaterialStyle(shader='emissive'),'none')
        self.assertNotEqual(lit.getpixel((175,105)),unlit.getpixel((175,105)))
        self.assertNotEqual(lit.getpixel((175,105)),emissive.getpixel((175,105)))

    def test_bundled_material_demo_and_windows_builder_inputs(self):
        path=ROOT/'levels'/'material_showcase.json'
        document=LevelDocument.load(path)
        self.assertTrue(document.data['terrain']['enabled'])
        self.assertEqual(len(ArenaSpec.from_dict(document.data).materials.slots),len(SLOTS))
        code=(ROOT/'tools/windows_builder.py').read_text(encoding='utf-8')
        self.assertIn("Path('levels/material_showcase.json')",code)
        for item in TEXTURES[1:]:
            self.assertIn(item,code)

    def test_frozen_assets_still_bundled_and_actors_untouched(self):
        src=(ROOT/'game/territory/arena.py').read_text(encoding='utf-8')
        self.assertIn('self._material_override(parent,kind)',src)
        self.assertIn("self._material_override(n,'deck')",src)
        self.assertNotIn('self._material_override(robot',src)
        builder=(ROOT/'tools/windows_builder.py').read_text(encoding='utf-8')
        self.assertIn('"assets"',builder)
        self.assertIn("'assets' / 'models' / 'robots' / 'Player.glb'",builder)

    def test_scene_and_terrain_use_material_runtime(self):
        arena=(ROOT/'game/territory/arena.py').read_text(encoding='utf-8')
        terrain=(ROOT/'game/territory/terrain_mesh.py').read_text(encoding='utf-8')
        for code in (arena,terrain):self.assertIn('apply_material(',code)
        self.assertIn('GeomVertexFormat.getV3n3c4t2()',terrain)
        self.assertIn('GeomVertexFormat.getV3n3c4t2()',
                      (ROOT/'game/territory/geometry.py').read_text(encoding='utf-8'))

    def test_3d_external_file_refresh_has_drag_safety(self):
        scene=(ROOT/'editor/scene3d.py').read_text(encoding='utf-8')
        self.assertIn('def _reload_external_map(',scene)
        self.assertIn('if self.dragging or self._drag_state is not None or self.doc.dirty:return',scene)

    @unittest.skipUnless(os.environ.get('BCT_MATERIAL_GUI_TEST')=='1',
                         'Live Tk validation needs DISPLAY and BCT_MATERIAL_GUI_TEST=1')
    def test_real_tk_live_preview_and_save(self):
        from editor.studio import Studio
        from editor.material_window import MaterialWindow
        import tkinter as tk
        root=tk.Tk()
        app=Studio(root)
        app.root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                app.doc.save(Path(tmp)/'material_gui.json')
                popup=MaterialWindow(app)
                try:
                    popup.win.update_idletasks()
                    self.assertTrue(popup.preview.image if hasattr(popup.preview,'image') else popup._image)
                    popup.pick('crystal')
                    popup.vars['tint'].set('#30EEAA')
                    popup.vars['shader'].set('emissive')
                    popup.vars['glow'].set(.9)
                    popup.apply()
                    fresh=LevelDocument.load(app.doc.path)
                    self.assertEqual(fresh.data['materials']['slots']['crystal']['glow'],.9)
                    self.assertEqual(fresh.data['materials']['slots']['crystal']['tint'],'#30EEAA')
                    popup.reset()
                    self.assertNotIn('crystal',LevelDocument.load(app.doc.path).data['materials']['slots'])
                finally:popup.win.destroy()
        finally:app.root.destroy()


if __name__=='__main__':unittest.main()
