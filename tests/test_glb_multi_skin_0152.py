"""Regression: the user's Enemy.glb could not be loaded as an Actor.

22 mesh nodes in the source file referenced 22 otherwise identical Skin objects;
panda3d-gltf 1.3.0 does not support this common multi-part case.
Test the compatible delivery without relying on a GPU or private test files.
"""
import copy
from pathlib import Path
import struct
import tempfile
import unittest
from game.player.glb_info import inspect_glb
from tools.normalize_multi_skin_glb import (
    GLB_BIN,read_glb,normalize_document,write_glb,convert
)
from tools.verify_models import inspect_characters

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'assets/models/robots'

class MultiSkinCompatibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc,cls.chunks=read_glb(BASE/'Enemy.glb')
        cls.binary=next(chunk for kind,chunk in cls.chunks if kind==GLB_BIN)

    def test_enemy_one_skinned_mesh_with_all_22_material_primitives(self):
        doc=self.doc
        self.assertEqual(len(doc['meshes']),1)
        self.assertEqual(len(doc['skins']),1)
        self.assertEqual(len(doc['meshes'][0]['primitives']),1)
        self.assertEqual(len(doc['materials']),1)
        self.assertEqual(set(p['material'] for p in doc['meshes'][0]['primitives']),{0})
        self.assertEqual(len(doc['skins'][0]['joints']),66)

    def test_all_embedded_animations_and_images_retained(self):
        self.assertEqual({a['name'] for a in self.doc['animations']},
                         {'Idle_Subtle','Walk','Hit_Chest','Hit_Knockback_RM','Sprint','Victory','Defeat'})
        self.assertEqual(len(self.doc['images']),2)  # one shared colour atlas + one roughness-metallic atlas
        self.assertEqual(len(self.doc['textures']),2)
        self.assertIn('THREE.GLTFExporter r185',self.doc['asset']['generator'])
        self.assertEqual(len(self.doc['nodes']),67)
        self.assertEqual(len(self.doc['scenes'][0]['nodes']),1)

    def test_conversion_metadata_and_bin_preservation(self):
        history=self.doc['extras']['behzad_conversion']
        self.assertEqual(history['source_meshes'],22)
        self.assertEqual(history['source_skins'],22)
        self.assertEqual(history['preserved_primitives'],22)
        self.assertGreater(len(self.binary),2_000_000)

    def make_multi(self):
        d=copy.deepcopy(self.doc)
        original_prim=d['meshes'][0]['primitives']
        d['meshes']=[{'primitives':original_prim},{'primitives':original_prim}]
        d['skins']=[d['skins'][0],copy.deepcopy(d['skins'][0])]
        d['nodes'].append({'name':'SecondPart','mesh':1,'skin':1})
        d['scenes'][0]['nodes'].append(len(d['nodes'])-1)
        return d

    def test_two_identical_skins_are_normalized_without_losing_data(self):
        src=self.make_multi()
        result=normalize_document(src,self.binary)
        self.assertEqual(result['animations'],src['animations'])
        self.assertEqual(result['accessors'],src['accessors'])
        self.assertEqual(result['images'],src['images'])
        self.assertEqual(result['materials'],src['materials'])
        self.assertEqual(len(result['meshes'][0]['primitives']),2)
        self.assertEqual(len(result['skins']),1)
        self.assertEqual(len(result['nodes']),67)

    def test_nonmatching_skin_is_rejected(self):
        src=self.make_multi()
        src['skins'][1]['joints']=list(reversed(src['skins'][1]['joints']))
        with self.assertRaisesRegex(ValueError,'different skeleton'):
            normalize_document(src,self.binary)

    def test_transformed_secondary_mesh_is_rejected(self):
        src=self.make_multi()
        src['nodes'][-1]['translation']=[.5,0,0]
        with self.assertRaisesRegex(ValueError,'own transform'):
            normalize_document(src,self.binary)

    def test_animation_of_removed_node_is_rejected(self):
        src=self.make_multi()
        src['animations'][0]['channels'][0]['target']['node']=67
        with self.assertRaisesRegex(ValueError,'Animation directly targets'):
            normalize_document(src,self.binary)

    def test_generated_glb_preserves_binary_and_all_content(self):
        src=self.make_multi()
        with tempfile.TemporaryDirectory() as temp:
            one=Path(temp)/'source.glb'
            two=Path(temp)/'compatible.glb'
            write_glb(src,self.chunks,one)
            convert(one,two)
            decoded, chunks=read_glb(two)
            self.assertEqual(next(chunk for kind,chunk in chunks if kind==GLB_BIN),self.binary)
            self.assertEqual(decoded['animations'],src['animations'])
            self.assertEqual(decoded['images'],src['images'])
            self.assertEqual(decoded['textures'],src['textures'])
            self.assertEqual(len(decoded['meshes'][0]['primitives']),2)
            self.assertEqual(len(decoded['skins']),1)

    def test_build_runs_real_panda3d_actor_probe(self):
        text=(ROOT/'tools/windows_builder.py').read_text(encoding='utf-8')
        self.assertIn("str(ROOT/'tools'/'verify_models.py'), '--live'",text)
        self.assertIn('smoke_test_every_map(log)',text)
        text=(ROOT/'RUN_MODEL_CHECK.bat').read_text(encoding='utf-8')
        self.assertIn('verify_models.py" --live',text)

    def test_verify_models_checks_compatibility(self):
        check=inspect_characters()
        self.assertEqual(check['1']['skins'],1)
        self.assertEqual(check['2']['skins'],1)
        self.assertEqual(check['2']['mesh_primitives'],1)

if __name__=='__main__':unittest.main()
