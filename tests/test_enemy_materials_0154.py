"""0.15.5: semantic regression after the 0.15.4 22-material model still rendered black.

Checks actual atlas pixels, the SAME single-material topology as working Player,
original triangle count, original animation set, and independent recolouring.
CPU checks cannot substitute for the real Panda3D GPU appearance smoke test.
"""
from pathlib import Path
from io import BytesIO
import hashlib
import json
import tempfile
import unittest
from PIL import Image
from tools.normalize_multi_skin_glb import read_glb,GLB_BIN
from tools.recolor_enemy_atlas import recolor
from tools.atlas_enemy_glb import MATERIAL_ORDER,decode_hex

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'assets/models/robots'


def image_from(doc,binary,index):
    v=doc['bufferViews'][doc['images'][index]['bufferView']]
    return Image.open(BytesIO(binary[v['byteOffset']:v['byteOffset']+v['byteLength']])).convert('RGB')


class EnemyAppearanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enemy,cls.chunks=read_glb(BASE/'Enemy.glb')
        cls.binary=next(b for kind,b in cls.chunks if kind==GLB_BIN)
        cls.colors=json.loads((BASE/'enemy_palette.json').read_text(encoding='utf-8'))['materials']

    def test_one_atlas_one_material_one_skin_one_primitive(self):
        d=self.enemy
        self.assertEqual((len(d['meshes']),len(d['skins'])),(1,1))
        self.assertEqual(len(d['meshes'][0]['primitives']),1)
        self.assertEqual((len(d['materials']),len(d['images']),len(d['textures'])),(1,2,2))
        pbr=d['materials'][0]['pbrMetallicRoughness']
        self.assertEqual(pbr['baseColorTexture']['index'],0)
        self.assertEqual(pbr['metallicRoughnessTexture']['index'],1)
        self.assertEqual(set(d['meshes'][0]['primitives'][0]['attributes']),
                         {'POSITION','NORMAL','TEXCOORD_0','JOINTS_0','WEIGHTS_0'})
        self.assertNotIn('extensionsUsed',d)

    def test_all_twenty_two_parts_have_visible_embedded_colours(self):
        d=self.enemy
        parts=d['extras']['behzad_atlas_conversion']['part_index_ranges']
        self.assertEqual(tuple(p['name'] for p in parts),MATERIAL_ORDER)
        with image_from(d,self.binary,0) as picture:
            self.assertEqual(picture.size,(1024,1024))
            for i,name in enumerate(MATERIAL_ORDER):
                with self.subTest(name=name):
                    r,g,b=picture.getpixel(((i%8)*128+64,(i//8)*256+128))
                    rr,gg,bb=decode_hex(self.colors[name])
                    for actual,expected in zip((r,g,b),(rr,gg,bb)):
                        self.assertLessEqual(abs(actual-expected),20)
        r,g,b=decode_hex(self.colors['jay.jacket_main'])
        self.assertGreater(r,1.8*g);self.assertGreater(r,3*b)
        self.assertEqual(len(self.colors),22)

    def test_all_original_triangles_joints_and_clips_present(self):
        d=self.enemy
        pr=d['meshes'][0]['primitives'][0]
        self.assertEqual(d['accessors'][pr['indices']]['count'],44213*3)
        self.assertEqual(d['accessors'][pr['attributes']['POSITION']]['count'],30520)
        self.assertEqual(len(d['skins'][0]['joints']),66)
        self.assertEqual({a['name'] for a in d['animations']},
                         {'Walk','Idle_Subtle','Hit_Chest','Hit_Knockback_RM','Sprint','Victory','Defeat'})
        records=d['extras']['behzad_atlas_conversion']['part_index_ranges']
        self.assertEqual(sum(r['index_count'] for r in records),44213*3)
        self.assertEqual(sum(r['vertices'] for r in records),30520)

    def test_orm_atlas_contains_nonzero_roughness(self):
        with image_from(self.enemy,self.binary,1) as im:
            for i in range(22):
                red,rough,metal=im.getpixel(((i%8)*128+64,(i//8)*256+128))
                self.assertEqual(red,255)
                self.assertGreaterEqual(rough,85)
                self.assertGreaterEqual(metal,0)

    def test_recolor_reuses_geometry_skeleton_and_animations(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t);p=path/'palette.json'
            data={'version':1,'materials':dict(self.colors)}
            data['materials']['jay.jacket_main']='#18DF9B'
            p.write_text(json.dumps(data),encoding='utf-8')
            target=path/'recolored.glb'
            recolor(BASE/'Enemy.glb',target,p)
            d,chunks=read_glb(target)
            self.assertEqual(d['meshes'],self.enemy['meshes'])
            self.assertEqual(d['skins'],self.enemy['skins'])
            self.assertEqual(d['animations'],self.enemy['animations'])
            b=next(c for k,c in chunks if k==GLB_BIN)
            with image_from(d,b,0) as im:
                i=MATERIAL_ORDER.index('jay.jacket_main')
                r,g,blue=im.getpixel(((i%8)*128+64,(i//8)*256+128))
                self.assertLess(r,60);self.assertGreater(g,180);self.assertGreater(blue,90)

    def test_player_original_geometry_skin_textures_and_four_clips_unmodified(self):
        from tools.author_skeletal_clips import parse_glb, LABEL
        d,b=parse_glb(BASE/'Player.glb')
        original=d['extras'][LABEL]
        self.assertEqual(original['animations'],4)
        self.assertEqual(hashlib.sha256(b[:original['binary_length']]).hexdigest(),
                         '26259e3f5bcc919cce18f8d19d9d28a1909ee94bf0c9b453505b67ea0f3aa3c7')

if __name__=='__main__':unittest.main()
