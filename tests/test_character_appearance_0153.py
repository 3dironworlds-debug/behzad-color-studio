"""0.15.4 regression: do not publish black GLBs or backward walking."""
import math
import sys
import types
from pathlib import Path
import unittest
from unittest.mock import patch, Mock
from game.core.state import ArenaSpec,Match
from game.player.orientation import glb_visual_heading
from game.player.rigged_assets import load_manifest
from game.territory.pbr_pipeline import install_pbr,pbr_options,PbrInitializationError
from tools.character_appearance_check import appearance_report

ROOT=Path(__file__).resolve().parents[1]

class AppearanceRegressionTests(unittest.TestCase):
    def test_both_supplied_glbs_have_actual_pbr_material_sources(self):
        details=appearance_report(ROOT)
        self.assertEqual(details['1']['model'],'Player.glb')
        self.assertEqual(details['2']['model'],'Enemy.glb')
        self.assertEqual(details['2']['materials'],1)
        self.assertGreater(details['1']['base_color_textured_materials'],0)
        self.assertGreater(details['2']['texture_images'],0)

    def test_no_silent_unlit_balanced_mode(self):
        for mode in ('balanced','high'):
            with self.subTest(mode=mode):
                with patch.dict(sys.modules,{'simplepbr':types.SimpleNamespace(init=Mock(return_value=object()))}):
                    init=sys.modules['simplepbr'].init
                    self.assertIsNotNone(install_pbr(object(),mode))
                    init.assert_called_once_with(**pbr_options(mode))

    def test_pbr_failure_is_explained_instead_of_black_characters(self):
        with patch.dict(sys.modules,{'simplepbr':types.SimpleNamespace(init=Mock(side_effect=RuntimeError('bad GPU shader')))}):
            with self.assertRaisesRegex(PbrInitializationError,'bad GPU shader'):
                install_pbr(object(),'balanced')

    def test_pbr_is_installed_before_any_shader_auto_in_both_entrypoints(self):
        for rel in ('game/app.py','editor/scene3d.py'):
            with self.subTest(rel=rel):
                src=(ROOT/rel).read_text(encoding='utf-8')
                self.assertNotIn('self.render.setShaderAuto()',src)
                self.assertIn('self.pbr_pipeline=install_pbr',src)

    def test_embedded_glb_front_aligned_in_8_directions_and_both_teams(self):
        rigs=load_manifest(ROOT/'assets/models/robots')
        for n in (1,2):
            self.assertEqual(rigs[n].forward_offset,180.)
            for dx,dy in [(0,1),(1,0),(0,-1),(-1,0),(1,1),(1,-1),(-1,1),(-1,-1)]:
                match=Match(ArenaSpec(width=10,height=8,spawns=((2,3),(7,4))))
                match.tick(1/60,{n:(dx,dy)})
                h=math.radians(glb_visual_heading(match.runners[n].heading,rigs[n].forward_offset))
                x,y=math.sin(h),-math.cos(h)  # Panda +H convention for -Y authored front
                norm=math.hypot(dx,dy)
                self.assertAlmostEqual(x,dx/norm,places=6)
                self.assertAlmostEqual(y,dy/norm,places=6)

    def test_main_runtime_checks_actor_mount_orientation(self):
        game=(ROOT/'game/player/robot.py').read_text(encoding='utf-8')
        smoke=(ROOT/'main.py').read_text(encoding='utf-8')
        self.assertIn('self.skinned_mount.setH(glb_visual_heading(',game)
        self.assertIn('glb_forward = robot.skinned_mount.getQuat(',smoke)
        self.assertIn('GLB {robot.number} facing away from movement',smoke)

    def test_windows_release_must_preflight_materials(self):
        builder=(ROOT/'tools/windows_builder.py').read_text(encoding='utf-8')
        self.assertIn('character_appearance_check.py',builder)
        self.assertIn('smoke_test_every_map(log)',builder)
        self.assertIn('smoke_test_high_quality(log)',builder)

if __name__=='__main__':unittest.main()
