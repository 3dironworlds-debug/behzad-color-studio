"""0.15.6: real authored skeletal clip blending must remain stable."""
import math
from pathlib import Path
import unittest
from game.player.skeletal_animation import SkeletalAnimationController,approach
from game.player.rigged_assets import load_manifest
from tools.animation_diagnostics import ProbeActor,run_probe

ROOT=Path(__file__).resolve().parents[1]
CLIPS={'idle':'Idle_Subtle','run':'Walk','hit':'Hit_Chest','knockback':'Hit_Knockback_RM'}

class CharacterAnimationTests(unittest.TestCase):
    def create(self):
        fake=ProbeActor()
        controller=SkeletalAnimationController(fake,CLIPS)
        return fake,controller

    def test_both_models_keep_authored_clips_and_glb_files(self):
        rigs=load_manifest(ROOT/'assets/models/robots')
        self.assertEqual([rigs[1].model.name,rigs[2].model.name],['Player.glb','Enemy.glb'])
        for spec in rigs.values():
            self.assertTrue(set(CLIPS.items()).issubset(set(spec.clips.items())))
            self.assertEqual({spec.clips[x] for x in ('sprint','victory','defeat')},{'Sprint','Victory','Defeat'})

    def test_actor_uses_true_multiclip_frame_blending(self):
        actor,ctl=self.create()
        self.assertIn(('blend',{'animBlend':True,'frameBlend':True}),actor.events)
        self.assertEqual([name for action,name in actor.events if action=='loop'],['Idle_Subtle','Walk'])
        self.assertEqual(actor.effects['Idle_Subtle'],1.)
        self.assertEqual(actor.effects['Walk'],0.)
        ctl.release()

    def test_walk_fades_in_without_popping_and_fades_out(self):
        actor,ctl=self.create()
        weights=[]
        for i in range(45):
            p=ctl.update(1/60,moving=True,activity=1.,now=i/60)
            weights.append(p.walk_weight)
            self.assertAlmostEqual(actor.effects['Walk']+actor.effects['Idle_Subtle'],1.,places=4)
        self.assertTrue(all(b>=a for a,b in zip(weights,weights[1:])))
        self.assertGreater(weights[-1],.99)
        stopped=[]
        for i in range(45):
            stopped.append(ctl.update(1/60,moving=False,activity=0.,now=i/60).walk_weight)
        self.assertTrue(all(b<=a for a,b in zip(stopped,stopped[1:])))
        self.assertLess(stopped[-1],.02)

    def test_frame_rate_independent_transition(self):
        for frequency in (30,60,120):
            actor,ctl=self.create()
            for i in range(frequency):
                ctl.update(1/frequency,moving=True,activity=1.,now=i/frequency)
            self.assertAlmostEqual(ctl.walk_weight,1-math.exp(-9.),places=5)
            ctl.release()

    def test_boost_and_slow_adjust_only_anim_play_rate(self):
        actor,ctl=self.create()
        for i in range(120):
            boosted=i<60
            pose=ctl.update(1/60,moving=True,activity=1.,boosted=boosted,slowed=not boosted)
        self.assertLess(pose.walk_rate,.8)
        self.assertAlmostEqual(actor.rates['Walk'],pose.walk_rate)

    def test_hit_and_knockback_crossfade_recover(self):
        actor,ctl=self.create()
        for label in ('hit','knockback'):
            self.assertTrue(ctl.react(label))
            self.assertIn(('play',CLIPS[label]),actor.events)
            seen_positive=False
            for i in range(55):
                ctl.update(1/60,moving=True,activity=1.,now=i/60)
                weight=actor.effects.get(CLIPS[label],0.)
                self.assertGreaterEqual(weight,0.)
                self.assertLessEqual(weight,1.)
                seen_positive=seen_positive or weight>0
                self.assertLessEqual(sum(actor.effects.get(CLIPS[c],0) for c in CLIPS),1.00001)
            self.assertTrue(seen_positive)
            self.assertEqual(actor.effects[CLIPS[label]],0.)
            self.assertIn(('stop',CLIPS[label]),actor.events)
        self.assertGreater(actor.effects['Walk'],.95)

    def test_repeated_hit_replaces_inflight_clip(self):
        actor,ctl=self.create()
        ctl.react('hit');ctl.update(.1,moving=True,activity=1.)
        ctl.react('knockback')
        self.assertEqual(actor.effects['Hit_Chest'],0.)
        self.assertIn(('stop','Hit_Chest'),actor.events)

    def test_visual_turn_recovery_and_finished_pose(self):
        actor,ctl=self.create()
        pose=ctl.update(.1,moving=True,activity=1.,heading_delta=25.,boosted=True)
        self.assertGreater(pose.turn_roll,0)
        self.assertLess(pose.visual_lean,0)
        pose=ctl.update(.2,moving=False,activity=0.,finished=True,won=True,now=.12)
        self.assertTrue(math.isfinite(pose.bounce))
        self.assertGreaterEqual(pose.bounce,0.)

    def test_invalid_frame_rejected_and_release_idempotent(self):
        actor,ctl=self.create()
        for dt in (-.01,.26,float('nan')):
            with self.assertRaises(ValueError):ctl.update(dt,moving=False,activity=0)
        ctl.release();ctl.release()
        with self.assertRaises(RuntimeError):ctl.update(.01,moving=False,activity=0)

    def test_game_and_preview_use_same_controller(self):
        game=(ROOT/'game/player/robot.py').read_text(encoding='utf-8')
        preview=(ROOT/'tools/character_turntable.py').read_text(encoding='utf-8')
        self.assertIn('SkeletalAnimationController',game)
        self.assertIn('SkeletalAnimationController',preview)
        self.assertIn('skinned_mount.setP(mixed.visual_lean+cinematic.pitch)',game)
        self.assertIn('skinned_mount.setR(mixed.turn_roll+cinematic.roll)',game)
        self.assertIn('self.skinned_mount.setH(glb_visual_heading(',game)
        self.assertIn("self.rig_spec.clips[clip]",game)

    def test_animation_probe_two_characters(self):
        report=run_probe()
        self.assertEqual(set(report),{'1','2'})
        self.assertGreater(report['1']['max_walk_rate'],1.15)
        self.assertLess(report['2']['min_walk_rate'],.87)

    def test_build_requires_animation_probe(self):
        src=(ROOT/'tools/windows_builder.py').read_text(encoding='utf-8')
        self.assertIn('animation_diagnostics.py',src)
        self.assertIn('animation_blend_report.json',src)

if __name__=='__main__':unittest.main()
