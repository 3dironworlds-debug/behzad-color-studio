"""0.15.8: actual newly authored glTF bone keyframes, not just procedural offsets."""
from __future__ import annotations
import hashlib
import math
from pathlib import Path
import tempfile
import unittest

from game.player.rigged_assets import load_manifest
from game.player.glb_info import inspect_glb
from game.player.skeletal_animation import SkeletalAnimationController
from tools.animation_diagnostics import ProbeActor,run_probe
from tools.author_skeletal_clips import (parse_glb,author,sampled,evaluate,unit,
                                          qmul,rotate,add3,LABEL,NEW_CLIPS)

ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/'assets/models/robots'
NEW={'Sprint','Victory','Defeat'}
OLD={'Hit_Chest','Hit_Knockback_RM','Idle_Subtle','Walk'}
SHA_ORIGINAL_BINARY={
 'Player.glb':'26259e3f5bcc919cce18f8d19d9d28a1909ee94bf0c9b453505b67ea0f3aa3c7',
 'Enemy.glb':'15339edd09298ce162c02de0554b72368ff7006cd543de1cf94829cbeb6fc895',
}


def skeleton_positions(meta,binary,animation_name,time):
    nodes=meta['nodes']
    parents={child:i for i,n in enumerate(nodes) for child in n.get('children',[])}
    index={n.get('name'):i for i,n in enumerate(nodes)}
    anim=next(a for a in meta['animations'] if a['name']==animation_name)
    samples=sampled(meta,binary,anim)
    cache={}
    def world(i):
        if i not in cache:
            n=nodes[i]
            q=evaluate(samples[(i,'rotation')],time,'rotation') if (i,'rotation') in samples else n.get('rotation',(0.,0.,0.,1.))
            p=evaluate(samples[(i,'translation')],time,'translation') if (i,'translation') in samples else n.get('translation',(0.,0.,0.))
            if i in parents:
                pp,pq=world(parents[i]);cache[i]=(add3(pp,rotate(pq,p)),qmul(pq,q))
            else:cache[i]=(p,q)
        return cache[i]
    return {name:world(index[name])[0] for name in ('head','spine_01','upperarm_l','upperarm_r','hand_l','hand_r','foot_l','foot_r')}

class AuthoredGlbTests(unittest.TestCase):
    def test_seven_real_skeletal_clips_on_both_models(self):
        for filename in SHA_ORIGINAL_BINARY:
            with self.subTest(filename=filename):
                info=inspect_glb(ASSETS/filename)
                self.assertEqual(set(info.animations),OLD|NEW)
                self.assertEqual((info.skins,info.joints,info.meshes,info.pbr_materials),(1,66,1,1))
                self.assertGreater(info.images,0)

    def test_original_animation_geometry_and_texture_buffer_byte_identical(self):
        for filename,digest in SHA_ORIGINAL_BINARY.items():
            meta,binary=parse_glb(ASSETS/filename)
            original=meta['extras'][LABEL]
            self.assertEqual(original['animations'],4)
            self.assertEqual(hashlib.sha256(binary[:original['binary_length']]).hexdigest(),digest)
            self.assertEqual(tuple(meta['animations'][i]['name'] for i in range(4)),
                             ('Hit_Chest','Hit_Knockback_RM','Idle_Subtle','Walk'))

    def test_three_clips_have_distinct_actual_bone_channel_keyframes(self):
        for filename in SHA_ORIGINAL_BINARY:
            meta,binary=parse_glb(ASSETS/filename)
            for anim in meta['animations'][-3:]:
                with self.subTest(filename=filename,clip=anim['name']):
                    self.assertIn(anim['name'],NEW)
                    self.assertEqual(len(anim['channels']),67)
                    self.assertEqual(len(anim['samplers']),67)
                    data=sampled(meta,binary,anim)
                    self.assertIn((3,'rotation'),data)
                    self.assertGreaterEqual(len(data[(3,'rotation')][0]),45)
                    for key,(times,values,interpolation) in data.items():
                        self.assertEqual(len(times),len(values))
                        self.assertEqual(interpolation,'LINEAR')
                        self.assertTrue(all(times[i+1][0]>times[i][0] for i in range(len(times)-1)))
                        if key[1]=='rotation':
                            self.assertTrue(all(abs(math.sqrt(sum(c*c for c in q))-1)<.002 for q in values))

    def test_victory_has_both_hands_above_shoulders_and_defeat_drops_head(self):
        for filename in SHA_ORIGINAL_BINARY:
            meta,binary=parse_glb(ASSETS/filename)
            idle=skeleton_positions(meta,binary,'Idle_Subtle',1.)
            win=skeleton_positions(meta,binary,'Victory',1.)
            lose=skeleton_positions(meta,binary,'Defeat',1.)
            self.assertGreater(win['hand_l'][1],win['upperarm_l'][1]+.14)
            self.assertGreater(win['hand_r'][1],win['upperarm_r'][1]+.14)
            self.assertGreater(idle['head'][1]-lose['head'][1],.08)

    def test_sprint_is_shorter_than_walk_and_has_new_rotations(self):
        for filename in SHA_ORIGINAL_BINARY:
            meta,binary=parse_glb(ASSETS/filename)
            walk=next(a for a in meta['animations'] if a['name']=='Walk')
            sprint=next(a for a in meta['animations'] if a['name']=='Sprint')
            w=sampled(meta,binary,walk);s=sampled(meta,binary,sprint)
            self.assertLess(s[(3,'rotation')][0][-1][0],w[(3,'rotation')][0][-1][0])
            self.assertNotEqual(evaluate(w[(3,'rotation')],.35,'rotation'),
                                evaluate(s[(3,'rotation')],.35,'rotation'))

    def test_authoring_can_recreate_from_new_glb_without_duplication(self):
        with tempfile.TemporaryDirectory() as dirname:
            path=Path(dirname)/'rebuild.glb'
            source=ASSETS/'Enemy.glb'
            author(source,path)
            before=hashlib.sha256(path.read_bytes()).digest()
            author(path,path)
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(),before)
            m,_=parse_glb(path)
            self.assertEqual(len(m['animations']),7)

    def test_manifest_explicit_cadence_and_new_clip_names(self):
        rigs=load_manifest(ASSETS)
        for rig in rigs.values():
            self.assertEqual({rig.clips[x] for x in ('sprint','victory','defeat')},NEW)
            self.assertAlmostEqual(rig.walk_cadence,1.18)
            self.assertTrue(rig.embedded)

class AnimationMixerTests(unittest.TestCase):
    def create(self,cadence=1.18):
        model=ProbeActor()
        clips={'idle':'Idle_Subtle','run':'Walk','hit':'Hit_Chest','knockback':'Hit_Knockback_RM',
               'sprint':'Sprint','victory':'Victory','defeat':'Defeat'}
        return model,SkeletalAnimationController(model,clips,walk_cadence=cadence)

    def test_mixer_plays_and_blends_all_seven_clips(self):
        actor,ctl=self.create()
        self.assertEqual([name for action,name in actor.events if action=='loop'],
                         ['Idle_Subtle','Walk','Sprint','Victory','Defeat'])
        for i in range(90):
            pose=ctl.update(1/60,moving=True,activity=1.,boosted=True,now=i/60)
        self.assertGreater(pose.sprint_weight,.75)
        self.assertGreater(actor.effects['Sprint'],.75)
        self.assertLess(actor.effects['Walk'],.02)
        self.assertAlmostEqual(sum(actor.effects.values()),1.,delta=.0001)
        self.assertGreater(actor.rates['Walk'],1.0)
        self.assertGreater(actor.rates['Sprint'],1.0)
        ctl.release()

    def test_finish_blends_to_authored_victory_and_defeat(self):
        actor,ctl=self.create()
        for i in range(90):pose=ctl.update(1/60,moving=False,activity=0.,finished=True,won=True,now=i/60)
        self.assertGreater(pose.victory_weight,.97)
        self.assertLess(actor.effects['Walk'],.02)
        for i in range(90):pose=ctl.update(1/60,moving=False,activity=0.,finished=True,won=False,now=2+i/60)
        self.assertGreater(pose.defeat_weight,.97)
        self.assertLess(actor.effects['Victory'],.02)
        self.assertAlmostEqual(sum(actor.effects.values()),1.,delta=.0001)
        ctl.release()

    def test_walk_cadence_tunable_without_changing_logical_motion(self):
        slow,sc=self.create(.75)
        fast,fc=self.create(1.50)
        for i in range(120):
            sp=sc.update(1/60,moving=True,activity=1.,now=i/60)
            fp=fc.update(1/60,moving=True,activity=1.,now=i/60)
        self.assertGreater(fp.walk_rate,sp.walk_rate*1.9)
        self.assertAlmostEqual(sc.walk_weight,fc.walk_weight)
        self.assertEqual(slow.effects['Walk'],fast.effects['Walk'])
        with self.assertRaises(ValueError):self.create(4.)
        sc.release();fc.release()

    def test_reaction_and_finish_mix_weights_are_bounded(self):
        actor,ctl=self.create()
        for i in range(90):
            if i==8:ctl.react('hit')
            p=ctl.update(1/60,moving=True,activity=1.,boosted=True,
                         finished=i>=30,won=True,now=i/60)
            self.assertGreaterEqual(min(actor.effects.values()),0.)
            self.assertLessEqual(sum(actor.effects.values()),1.00001)
        self.assertGreater(p.victory_weight,.95)
        ctl.release()

    def test_preview_and_live_build_require_new_clips(self):
        tool=(ROOT/'tools/character_turntable.py').read_text(encoding='utf-8')
        builder=(ROOT/'tools/windows_builder.py').read_text(encoding='utf-8')
        verification=(ROOT/'tools/verify_models.py').read_text(encoding='utf-8')
        for key in ('7','8','9'):
            self.assertIn("self.accept('"+key+"'",tool)
        self.assertIn('character_turntable.py',builder)
        self.assertIn("'Sprint','Victory','Defeat'",verification)
        self.assertIn('verify_models.py',builder)

if __name__=='__main__':unittest.main()
