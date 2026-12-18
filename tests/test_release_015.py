"""0.15 acceptance: clean Persian lobby and mandatory bundled GLB Actors.

Headless tests do not pretend to confirm on-device Windows Panda3D rendering.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch
from game.ui.lobby_layout import VERSION,PANELS,HEADER,FOOTER,scale_for_aspect,validate_layout
from game.player.rigged_assets import load_manifest,try_attach_actor,CharacterLoadError
from game.player.glb_info import inspect_glb
from tools.windows_builder import BUILD_VERSION,check_packaging_inputs

ROOT=Path(__file__).resolve().parents[1]

class LobbyDesignTests(unittest.TestCase):
    def test_three_distinct_columns_do_not_overlap(self):
        self.assertTrue(validate_layout())
        self.assertEqual(set(PANELS),{'game_mode','match','launch'})
        self.assertFalse(PANELS['match'].intersects(HEADER))
        self.assertFalse(PANELS['match'].intersects(FOOTER))

    def test_lobby_scales_to_typical_pc_displays(self):
        for ratio in (4/3,16/10,16/9,21/9):
            with self.subTest(aspect=ratio):
                factor=scale_for_aspect(ratio)
                self.assertGreater(factor,0.70)
                for panel in PANELS.values():
                    l,r,b,t=panel.bounds
                    self.assertLessEqual(r*factor,ratio+.001)
                    self.assertGreaterEqual(l*factor,-ratio-.001)
                    self.assertLessEqual(t*factor,1)
                    self.assertGreaterEqual(b*factor,-1)

    def test_bad_resolution_rejected(self):
        with self.assertRaises(ValueError):scale_for_aspect(0)

    def test_lobby_uses_no_large_embedded_text_splash(self):
        source=(ROOT/'game/ui/interface.py').read_text(encoding='utf-8')
        body=source.split('def build_lobby(self):')[1].split('def lobby_action(')[0]
        self.assertIn('self._lobby_chrome()',body)
        self.assertNotIn('self.background.show()',body)
        self.assertIn('lobby_arena_preview.png',body)
        self.assertIn('شروع مسابقه',body)
        self.assertIn('ساخت اتاق شبکه',body)
        self.assertIn('پیوستن به اتاق',body)

    def test_lobby_artwork_exists_without_splash_headline(self):
        from PIL import Image
        p=ROOT/'assets/ui/lobby_arena_preview.png'
        with Image.open(p) as image:
            self.assertEqual(image.size,(850,336))
            image.load()

    def test_network_ready_controls_remain_in_lobby(self):
        s=(ROOT/'game/ui/interface.py').read_text(encoding='utf-8')
        for text in ('toggle_lan_ready','can_start(self.app.peer_connected)',
                     'host_begin_match','join_lan(e.get())','self.app.refresh_lan_hosts'):
            self.assertIn(text,s)

class MandatoryCharactersTests(unittest.TestCase):
    def test_rigs_resolve_both_uploaded_models_in_all_game_modes(self):
        models=load_manifest(ROOT/'assets/models/robots')
        self.assertEqual({t:r.model.name for t,r in models.items()},
                         {1:'Player.glb',2:'Enemy.glb'})
        for rig in models.values():
            self.assertEqual(rig.clips['idle'],'Idle_Subtle')
            self.assertEqual(rig.clips['run'],'Walk')
            self.assertTrue(rig.embedded)

    def test_game_and_three_d_editor_use_same_character_factory(self):
        for file in ('game/app.py','editor/scene3d.py'):
            src=(ROOT/file).read_text(encoding='utf-8')
            self.assertIn('Robot(self.world,i,self.match.runners[i])',src)
        source=(ROOT/'game/player/robot.py').read_text(encoding='utf-8')
        self.assertIn('try_attach_actor(self.root, number)',source)

    def test_invalid_actor_is_not_silently_replaced(self):
        fake_direct=types.ModuleType('direct')
        fake_actor=types.ModuleType('direct.actor')
        fake_actor_mod=types.ModuleType('direct.actor.Actor')
        class BrokenActor:
            def __init__(self,*args,**kwargs):raise RuntimeError('Invalid GLB runtime')
        fake_actor_mod.Actor=BrokenActor
        fake_panda=types.ModuleType('panda3d')
        fake_core=types.ModuleType('panda3d.core')
        fake_core.Filename=type('Filename',(),{'fromOsSpecific':staticmethod(lambda p: types.SimpleNamespace(getFullpath=lambda:p))})
        fake_gltf=types.ModuleType('gltf')
        mocked={'direct':fake_direct,'direct.actor':fake_actor,
                'direct.actor.Actor':fake_actor_mod,
                'panda3d':fake_panda,'panda3d.core':fake_core,'gltf':fake_gltf}
        with patch.dict(sys.modules,mocked),patch.dict(os.environ,{'BCT_ALLOW_LEGACY_MODELS':'0'}):
            with self.assertRaisesRegex(CharacterLoadError,'Player.glb'):
                try_attach_actor(object(),1,base=ROOT/'assets/models/robots')
            with self.assertRaisesRegex(CharacterLoadError,'Enemy.glb'):
                try_attach_actor(object(),2,base=ROOT/'assets/models/robots')

    def test_rigged_characters_retained_with_animation_assets(self):
        for filename in ('Player.glb','Enemy.glb'):
            record=inspect_glb(ROOT/'assets/models/robots'/filename)
            self.assertTrue({'Walk','Idle_Subtle','Hit_Chest','Hit_Knockback_RM'}.issubset(record.animations))

    def test_every_map_is_inspected_in_frozen_build(self):
        builder=(ROOT/'tools/windows_builder.py').read_text(encoding='utf-8')
        self.assertIn("(ROOT/'levels').glob('*.json')",builder)
        self.assertIn('smoke_test_every_map(log)',builder)
        self.assertIn("'--smoke-test'",builder)
        self.assertIn('Old release preserved',builder)

    def test_version_is_visible_and_packaged(self):
        self.assertEqual(VERSION,'0.17.11.2')
        self.assertEqual(BUILD_VERSION,VERSION)
        check_packaging_inputs()
        self.assertIn(VERSION,(ROOT/'editor/studio.py').read_text(encoding='utf-8'))
        self.assertIn(VERSION,(ROOT/'game/app.py').read_text(encoding='utf-8'))
        self.assertIn(VERSION,(ROOT/'editor/scene3d.py').read_text(encoding='utf-8'))
        self.assertTrue((ROOT/'RUN_LATEST_EXE.bat').exists())

if __name__=='__main__':unittest.main()
