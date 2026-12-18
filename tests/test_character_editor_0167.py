"""Version 0.16.7: real user-supplied GLB authoring safeguards and mixing tests."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from game.player.character_authoring import (
    CLIPS,DEFAULTS,TRANSITIONS,NUMBERS,import_glb,imported_models,read_character,
    reset_character,save_character,validate_glb,
)
from game.player.rigged_assets import load_manifest
from game.player.skeletal_animation import SkeletalAnimationController
from tools.animation_diagnostics import ProbeActor

ROOT=Path(__file__).resolve().parents[1]
REAL=ROOT/'assets/models/robots'


def fields(team):
    return {**DEFAULTS[team],**{key:v[2] for key,v in TRANSITIONS.items()}}


class CharacterAuthoringTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name)/'robots'
        self.base.mkdir()
        for name in ('Player.glb','Enemy.glb','manifest.json'):
            shutil.copy2(REAL/name,self.base/name)

    def test_untouched_original_models_are_structurally_valid(self):
        for name in ('Player.glb','Enemy.glb'):
            data=validate_glb(self.base/name)
            self.assertEqual(data['joints'],66)
            self.assertEqual(set(CLIPS.values())-set(data['animations']),set())

    def test_originals_not_modified_after_import_and_activation(self):
        initial={name:sha256((self.base/name).read_bytes()).hexdigest() for name in ('Player.glb','Enemy.glb')}
        imported=import_glb(self.base,REAL/'Player.glb')
        self.assertTrue(imported.is_relative_to(self.base/'custom'))
        self.assertEqual(imported,import_glb(self.base,REAL/'Player.glb'))
        self.assertEqual(len(imported_models(self.base)),1)
        save_character(self.base,1,model='custom/'+imported.name,settings=fields(1))
        loaded=load_manifest(self.base)
        self.assertEqual(loaded[1].model,imported)
        self.assertEqual(loaded[2].model.name,'Enemy.glb')
        self.assertEqual(initial,{name:sha256((self.base/name).read_bytes()).hexdigest() for name in initial})
        self.assertTrue((self.base/'manifest.previous.json').is_file())

    def test_import_does_not_activate_and_reset_restores_original(self):
        before=(self.base/'manifest.json').read_bytes()
        p=import_glb(self.base,REAL/'Enemy.glb')
        self.assertEqual(before,(self.base/'manifest.json').read_bytes())
        save_character(self.base,2,model='custom/'+p.name,settings=fields(2))
        reset_character(self.base,2)
        spec=load_manifest(self.base)
        self.assertEqual(spec[2].model.name,'Enemy.glb')
        self.assertEqual(spec[2].walk_cadence,1.18)
        self.assertEqual(spec[1].model.name,'Player.glb')

    def test_invalid_glb_is_rejected_before_library_copy(self):
        damaged=Path(self.temp.name)/'missing_victory.glb'
        damaged.write_bytes((REAL/'Player.glb').read_bytes().replace(b'"Victory"',b'"V!ctory"',1))
        with self.assertRaisesRegex(ValueError,'Missing required'):
            import_glb(self.base,damaged)
        self.assertFalse((self.base/'custom').exists())

    def test_rejects_wrong_team_path_escape_and_nan(self):
        for model in ('../Enemy.glb','C:/malware.glb','custom/../../Player.glb','Enemy.glb'):
            with self.assertRaises(ValueError):save_character(self.base,1,model=model,settings=fields(1))
        for team in (0,3,True):
            with self.assertRaises(ValueError):read_character(self.base,team)
        bad=fields(1);bad['walk_cadence']=float('nan')
        with self.assertRaises(ValueError):save_character(self.base,1,model='Player.glb',settings=bad)
        self.assertFalse((self.base/'manifest.previous.json').exists())

    def test_all_transition_ranges_and_invalid_manifest_rejected(self):
        for key in TRANSITIONS:
            edited=fields(1);edited[key]=TRANSITIONS[key][0]
            save_character(self.base,1,model='Player.glb',settings=edited)
            spec=load_manifest(self.base)[1]
            self.assertAlmostEqual(getattr(spec,key),TRANSITIONS[key][0])
            edited[key]=TRANSITIONS[key][1]+.001
            with self.assertRaises(ValueError):save_character(self.base,1,model='Player.glb',settings=edited)
        before=(self.base/'manifest.json').read_bytes()
        data=json.loads(before);data['runners']['blue']['walk_fade_out']=float('inf')
        (self.base/'invalid.json').write_text(json.dumps(data),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'transition'):
            load_manifest(self.base,filename='invalid.json')
        self.assertEqual(before,(self.base/'manifest.json').read_bytes())

    def test_atomic_replace_failure_never_changes_active_file(self):
        before=(self.base/'manifest.json').read_bytes()
        new=fields(1);new['scale']=1.33
        with patch('game.player.character_authoring.os.replace',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):save_character(self.base,1,model='Player.glb',settings=new)
        self.assertEqual((self.base/'manifest.json').read_bytes(),before)
        self.assertFalse(list(self.base.glob('.manifest_*.json')))

    def test_preview_and_runtime_entrypoints_are_connected(self):
        src=(ROOT/'editor/studio.py').read_text(encoding='utf-8')
        self.assertIn('self.open_character_editor',src)
        self.assertIn('CharacterWindow',src)
        main=(ROOT/'main.py').read_text(encoding='utf-8')
        self.assertIn('--character-preview',main)
        self.assertIn('Viewer(team=args.character_team',main)
        self.assertIn('load_manifest', (ROOT/'release_game.py').read_text(encoding='utf-8'))
        turntable=(ROOT/'tools/character_turntable.py').read_text(encoding='utf-8')
        self.assertIn('validate_glb(path)',turntable)
        self.assertIn('getAnimNames()',turntable)

    def test_animation_profile_changes_real_mixer_response(self):
        clips=dict(CLIPS)
        fast=SkeletalAnimationController(ProbeActor(),clips,walk_fade_in=.045,hit_fade_in=.04)
        slow=SkeletalAnimationController(ProbeActor(),clips,walk_fade_in=.60,hit_fade_in=.25)
        a=fast.update(.10,moving=True,activity=1.,now=.1).walk_weight
        b=slow.update(.10,moving=True,activity=1.,now=.1).walk_weight
        self.assertGreater(a,b+.40)
        self.assertTrue(fast.react('hit'))
        self.assertTrue(slow.react('hit'))
        fa=fast.update(.05,moving=True,activity=1.,now=.15).reaction_weight
        sl=slow.update(.05,moving=True,activity=1.,now=.15).reaction_weight
        self.assertGreater(fa,sl)
        self.assertTrue(0<=fa<=1)
        self.assertTrue(0<=sl<=1)
        fast.release();slow.release()

    def test_valid_profile_survives_json_roundtrip_and_preserves_other_team(self):
        orig=read_character(self.base,2)[0]
        new=fields(1);new.update(walk_fade_in=.25,walk_fade_out=.44,hit_fade_in=.12,
                                 hit_fade_out=.30,walk_cadence=1.36,forward_offset=170.)
        save_character(self.base,1,model='Player.glb',settings=new)
        active=load_manifest(self.base)
        self.assertEqual(active[1].walk_cadence,1.36)
        self.assertEqual(active[1].forward_offset,170.)
        self.assertEqual(active[1].hit_fade_out,.30)
        self.assertEqual(read_character(self.base,2)[0],orig)

    @unittest.skipUnless(os.environ.get('BCT_CHARACTER_GUI_TEST')=='1','Requires a Tk display')
    def test_live_character_window_has_persian_images_and_visible_actions(self):
        import tkinter as tk
        from editor.studio import Studio
        from editor.character_window import CharacterWindow
        root=tk.Tk();root.geometry('1240x810')
        try:
            studio=Studio(root)
            win=CharacterWindow(studio)
            try:
                root.update_idletasks();root.update()
                self.assertTrue(win.win.winfo_ismapped())
                self.assertEqual(len(win.entries),8)
                self.assertEqual(win.clip_list.size(),7)
                self.assertTrue(win.save.__call__)
                for child in win.win.winfo_children():
                    if child.winfo_class()=='Label' and child.cget('image'):
                        break
                else:self.fail('No rasterized Persian heading image in character editor')
                self.assertLess(win.win.winfo_reqheight(),root.winfo_screenheight()+200)
            finally:win.win.destroy()
        finally:root.destroy()

if __name__=='__main__':unittest.main()
