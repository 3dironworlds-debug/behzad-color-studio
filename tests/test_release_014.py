"""0.14 acceptance: actual supplied GLB skeletons, clips and PBR integration."""
from __future__ import annotations
from pathlib import Path
import json
import tempfile
import unittest
from unittest import mock
from game.player.glb_info import inspect_glb
from game.player.rigged_assets import load_manifest
from game.territory.pbr_pipeline import install_pbr
from tools.verify_models import inspect_characters

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'assets/models/robots'

class ActualGlbTests(unittest.TestCase):
    def test_files_are_complete_binary_glb(self):
        expected={'Player.glb':2418668,'Enemy.glb':2495884}
        for filename,size in expected.items():
            with self.subTest(filename=filename):
                path=BASE/filename
                self.assertGreater(path.stat().st_size,size)
                self.assertEqual(path.read_bytes()[:4],b'glTF')

    def test_real_embedded_animation_names(self):
        for filename in ('Player.glb','Enemy.glb'):
            with self.subTest(filename=filename):
                data=inspect_glb(BASE/filename)
                self.assertEqual(set(data.animations),{'Hit_Chest','Hit_Knockback_RM','Idle_Subtle','Walk','Sprint','Victory','Defeat'})
                self.assertGreater(data.joints,60)

    def test_player_has_one_skinned_mesh(self):
        data=inspect_glb(BASE/'Player.glb')
        self.assertEqual((data.skins,data.meshes),(1,1))

    def test_enemy_keeps_original_22_parts_in_a_single_skin(self):
        data=inspect_glb(BASE/'Enemy.glb')
        self.assertEqual((data.skins,data.meshes),(1,1))
        from tools.normalize_multi_skin_glb import read_glb
        document,_=read_glb(BASE/'Enemy.glb')
        self.assertEqual(len(document['meshes'][0]['primitives']),1)
        self.assertEqual(len(document['materials']),1)

    def test_materials_and_embedded_images(self):
        data=[inspect_glb(BASE/x) for x in ('Player.glb','Enemy.glb')]
        for x in data:
            self.assertGreater(x.pbr_materials,0)
            self.assertGreater(x.images,0)
        self.assertEqual(data[1].materials,data[0].materials)

    def test_manifest_uses_real_models_by_default(self):
        rigs=load_manifest(BASE)
        self.assertEqual(set(rigs),{1,2})
        self.assertEqual(rigs[1].model.name,'Player.glb')
        self.assertEqual(rigs[2].model.name,'Enemy.glb')
        self.assertTrue(all(r.embedded for r in rigs.values()))
        self.assertEqual(rigs[1].clips['run'],'Walk')

    def test_inspection_script_guards_both_models(self):
        output=inspect_characters()
        self.assertEqual(output['1']['skins'],1)
        self.assertEqual(output['2']['skins'],1)
        self.assertEqual(output['2']['mesh_primitives'],1)

    def test_invalid_glb_header_detected(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'broken.glb';p.write_bytes(b'glTF' + b'\x00'*20)
            with self.assertRaises(ValueError):inspect_glb(p)

    def test_missing_clip_in_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            (base/'Player.glb').write_bytes((BASE/'Player.glb').read_bytes())
            manifest={'version':2,'runners':{'blue':{'model':'Player.glb',
                      'clips':{'idle':'Idle_Subtle','run':'NotRealAnimation'}}}}
            (base/'manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
            with self.assertRaises(ValueError):load_manifest(base)

    def test_path_escape_in_new_glb_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            (base/'manifest.json').write_text(json.dumps({'version':2,'runners':{
                'blue':{'model':'../Player.glb','clips':{'idle':'Idle_Subtle','run':'Walk'}}}}),encoding='utf-8')
            with self.assertRaises(ValueError):load_manifest(base)

class PbrBuildTests(unittest.TestCase):
    def test_both_graphics_tiers_require_character_pbr(self):
        from game.territory.pbr_pipeline import pbr_options
        for quality in ('balanced','high'):
            opts=pbr_options(quality)
            self.assertTrue(opts['use_normal_maps'])
            self.assertTrue(opts['enable_shadows'])

    def test_bad_quality_rejected(self):
        with self.assertRaises(ValueError):install_pbr(object(),'ultra')

    def test_versioned_builder_packages_models_and_shaders(self):
        from tools.windows_builder import BUILD_VERSION,builder_args,check_packaging_inputs
        self.assertEqual(BUILD_VERSION,'0.17.11.1')
        argv=' '.join(builder_args(Path('python.exe')))
        self.assertIn('gltf',argv)
        self.assertIn('simplepbr',argv)
        check_packaging_inputs()

    def test_runtime_smoke_rejects_procedural_fallback(self):
        source=(ROOT/'main.py').read_text(encoding='utf-8')
        self.assertIn('robot.skinned_actor is None',source)
        self.assertIn('available={str(a) for a in robot.skinned_actor.getAnimNames()}',source)
        self.assertIn('app.pbr_pipeline is None',source)

    def test_actors_use_panda_native_embedded_animation_names(self):
        source=(ROOT/'game/player/rigged_assets.py').read_text(encoding='utf-8')
        self.assertIn('actor.getAnimNames()',source)
        self.assertIn('actor.loop(',source)
        self.assertIn('import gltf',source)
        robot=(ROOT/'game/player/robot.py').read_text(encoding='utf-8')
        self.assertIn('self.rig_spec.clips[clip]',robot)
        self.assertIn('self.skinned_actor.cleanup()',robot)

    def test_3d_editor_releases_skinned_characters_on_rebuild(self):
        text=(ROOT/'editor/scene3d.py').read_text(encoding='utf-8')
        self.assertIn('robot.release()  # stop GLB animations',text)
        self.assertIn('self.pbr_pipeline=install_pbr',text)

    def test_network_probe_script_remains_available(self):
        self.assertTrue((ROOT/'LAN_GAMEPLAY_HOST.bat').exists())
        self.assertTrue((ROOT/'LAN_GAMEPLAY_GUEST.bat').exists())
        self.assertTrue((ROOT/'LAN_SOAK_SELFTEST.bat').exists())

if __name__=='__main__':unittest.main()
