"""Version 0.16.8: physics authoring, rigid-body solver and LAN authority."""
import copy
import json
from pathlib import Path
import unittest
from dataclasses import replace
from game.physics.world import (BodySpec, PhysicsSettings, PhysicsWorld,
                                ballistic_arc, FLOOR, MAX_BODIES)
from game.core.state import ArenaSpec, Match
from game.network.protocol import level_data, apply_snapshot, encode
from editor.model import LevelDocument

ROOT=Path(__file__).resolve().parents[1]


def level_with_physics(*bodies, gravity=9.8, drag=.16):
    data=LevelDocument.blank().data
    data['physics']={'enabled':True,'gravity':gravity,'drag':drag,
                     'bodies':[b.to_dict() for b in bodies]}
    return ArenaSpec.from_dict(data)


class PhysicsTests(unittest.TestCase):
    def test_legacy_map_does_not_enable_physics(self):
        for file in (ROOT/'levels').glob('*.json'):
            spec=ArenaSpec.from_dict(json.loads(file.read_text(encoding='utf-8')))
            if file.name!='physics_showcase.json':
                self.assertFalse(spec.physics.enabled,file.name)

    def test_default_blank_has_disabled_physics(self):
        doc=LevelDocument.blank()
        self.assertFalse(doc.data['physics']['enabled'])
        self.assertEqual(Match(ArenaSpec.from_dict(doc.data)).physics.snapshot(),[])

    def test_invalid_enabled_and_bounds_rejected(self):
        base=LevelDocument.blank().data
        for key,value in [('enabled',1),('gravity',float('nan')),('gravity',0),
                          ('drag',-1),('drag',40)]:
            config=PhysicsSettings().to_dict()
            config[key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                PhysicsSettings.from_dict(config,14,10)

    def test_invalid_body_fields_rejected(self):
        body=BodySpec(3,3).to_dict()
        for key,value in [('x',1.0),('y',-1),('kind','script'),('mass',0),
                          ('bounce',2),('height',float('inf')),('vx',True),
                          ('vy',-100),('destructible',1),('unknown',3)]:
            item=dict(body);item[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                PhysicsSettings.from_dict({'enabled':True,'bodies':[item]},14,10)

    def test_colliding_spawn_obstacle_duplicate_and_limit_rejected(self):
        for positions in [[BodySpec(1,4)], [BodySpec(3,3),BodySpec(3,3)],
                          [BodySpec(4,2)], [BodySpec(i%14, i//14) for i in range(MAX_BODIES+1)]]:
            with self.assertRaises(ValueError):
                PhysicsSettings(True,bodies=tuple(positions)).validate(14,10,((4,2),),((1,4),(12,5)))

    def test_gravity_lands_without_tunneling(self):
        match=Match(level_with_physics(BodySpec(3,3,height=4.5)))
        for _ in range(900):match.tick(1/60)
        b=match.physics.bodies[0]
        self.assertAlmostEqual(b.z,FLOOR+.37,places=3)
        self.assertLess(abs(b.vz),1e-4)
        self.assertTrue(-20<b.x<20)

    def test_bounce_then_decay(self):
        match=Match(level_with_physics(BodySpec(3,3,height=3.,bounce=.8)))
        z=[]
        for _ in range(120):
            match.tick(1/60);z.append(match.physics.bodies[0].z)
        self.assertLess(min(z),1.1)
        self.assertGreater(max(z[50:]),FLOOR+.45)

    def test_static_wall_collision(self):
        doc=LevelDocument.blank()
        doc.data['blocked']=[[4,3]]
        doc.set_physics({'enabled':True,'bodies':[BodySpec(3,3,height=1.0,vx=5.0).to_dict()]})
        match=Match(ArenaSpec.from_dict(doc.data))
        for _ in range(180):match.tick(1/60)
        self.assertLess(match.physics.bodies[0].x,match.cell_center(4,3)[0])

    def test_arena_boundary_bounces(self):
        m=Match(level_with_physics(BodySpec(0,3,vx=-6.)))
        m.tick(.05)
        half=m.spec.width*m.spec.tile_size/2-.37
        self.assertGreaterEqual(m.physics.bodies[0].x,-half-1e-8)

    def test_pairwise_collision_avoids_coincident_props(self):
        m=Match(level_with_physics(BodySpec(3,3,vx=6.),BodySpec(4,3,vx=-6.)))
        for _ in range(12):m.tick(1/60)
        a,b=m.physics.bodies
        self.assertGreaterEqual(((a.x-b.x)**2+(a.y-b.y)**2+(a.z-b.z)**2)**.5,.71)

    def test_blast_pushes_nonbreakable(self):
        m=Match(level_with_physics(BodySpec(4,4,destructible=False)))
        b=m.physics.bodies[0]
        m.physics.blast(b.x,b.y,4.)
        self.assertFalse(b.broken)
        self.assertGreater(b.vz,0.)

    def test_close_blast_breaks_breakable(self):
        m=Match(level_with_physics(BodySpec(4,4,destructible=True)))
        b=m.physics.bodies[0]
        m.physics.blast(b.x,b.y,4.)
        self.assertTrue(b.broken)
        self.assertEqual(m.physics.shattered,[0])
        m.tick(1/60)
        self.assertTrue(b.broken)

    def test_far_blast_has_no_effect(self):
        m=Match(level_with_physics(BodySpec(4,4)))
        before=m.physics.snapshot()
        m.physics.blast(100,100,2.)
        self.assertEqual(before,m.physics.snapshot())

    def test_grenade_uses_same_authoritative_physics(self):
        spec=level_with_physics(BodySpec(4,4,destructible=False))
        m=Match(spec)
        b=m.physics.bodies[0]
        m.throw_grenade(1)
        for bomb in m.grenades:
            bomb['x'],bomb['y']=b.x,b.y
        for _ in range(150):m.tick(1/60)
        self.assertGreater(abs(b.x-m.cell_center(4,4)[0])+abs(b.y-m.cell_center(4,4)[1]),.02)

    def test_physics_does_not_change_capture_or_player_collision(self):
        physics=level_with_physics(BodySpec(4,4),BodySpec(5,4))
        legacy=replace(physics,physics=PhysicsSettings())
        a,b=Match(physics),Match(legacy)
        for _ in range(90):
            a.tick(1/60,{1:(1.,0.)});b.tick(1/60,{1:(1.,0.)})
        self.assertEqual(a.owner,b.owner)
        self.assertEqual(a.score,b.score)
        self.assertAlmostEqual(a.runners[1].x,b.runners[1].x)

    def test_editor_undo_save_and_reload(self):
        doc=LevelDocument.blank()
        first=doc.data['physics'].copy()
        self.assertTrue(doc.set_physics(level_with_physics(BodySpec(3,3)).physics.to_dict()))
        self.assertTrue(doc.dirty)
        self.assertTrue(doc.undo())
        self.assertEqual(doc.data['physics'],first)
        self.assertTrue(doc.redo())
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            doc.save(Path(tmp)/'level.json')
            loaded=LevelDocument.load(Path(tmp)/'level.json')
            self.assertEqual(loaded.data['physics'],doc.data['physics'])

    def test_lan_transmits_physics_configuration(self):
        source=level_with_physics(BodySpec(3,3,destructible=False))
        copy_spec=ArenaSpec.from_dict(level_data(source))
        self.assertEqual(source.physics,copy_spec.physics)
        self.assertLess(len(encode({'type':'level','level':level_data(source)})),262144)

    def test_lan_snapshot_authoritative_roundtrip(self):
        spec=level_with_physics(BodySpec(3,3),BodySpec(8,3))
        host=Match(spec);guest=Match(spec)
        for _ in range(40):host.tick(1/60)
        apply_snapshot(guest,json.loads(json.dumps(host.snapshot())))
        self.assertEqual(host.physics.snapshot(),guest.physics.snapshot())
        self.assertEqual(host.owner,guest.owner)

    def test_lan_rejects_invalid_payload_before_physics_mutates(self):
        spec=level_with_physics(BodySpec(3,3))
        guest=Match(spec)
        before=guest.physics.snapshot()
        snap=json.loads(json.dumps(guest.snapshot()))
        for invalid in ([{'x':float('nan'),'y':0}],[],
                        [{**snap['physics'][0],'broken':0}],
                        [{**snap['physics'][0],'vx':float('inf')}],
                        [{**snap['physics'][0],'unexpected':1}]):
            new=copy.deepcopy(snap);new['physics']=invalid
            with self.assertRaises(ValueError):apply_snapshot(guest,new)
            self.assertEqual(before,guest.physics.snapshot())

    def test_ballistic_arc_endpoints_and_peak(self):
        start=(-4,-2,.7);end=(4,2,.7)
        self.assertEqual(ballistic_arc(start,end,0.),start)
        self.assertAlmostEqual(ballistic_arc(start,end,1.)[2],end[2])
        self.assertGreater(ballistic_arc(start,end,.5)[2],1.5)
        self.assertAlmostEqual(ballistic_arc(start,end,.5)[0],0.)

    def test_ballistic_invalid_time_and_coordinate(self):
        for progress in (-1,2,float('nan'),True):
            with self.assertRaises(ValueError):ballistic_arc((0,0,1),(1,1,1),progress)

    def test_scene_renderer_uses_authoritative_physics_world(self):
        renderer=(ROOT/'game/territory/arena.py').read_text(encoding='utf-8')
        self.assertIn('_physics_objects()',renderer)
        self.assertIn('self.session.physics.bodies',renderer)
        self.assertIn('_update_physics_objects(dt)',renderer)
        editor=(ROOT/'editor/physics_window.py').read_text(encoding='utf-8')
        self.assertIn('studio._label',editor)
        self.assertIn('studio._button',editor)

    def test_live_tk_window_under_virtual_display(self):
        import os
        if os.environ.get('BCT_PHYSICS_GUI_TEST')!='1':
            self.skipTest('Tk live test requires Xvfb and BCT_PHYSICS_GUI_TEST=1')
        import tkinter as tk
        from editor.studio import Studio
        from editor.physics_window import PhysicsWindow
        root=tk.Tk()
        try:
            studio=Studio(root)
            panel=PhysicsWindow(studio)
            root.update()
            self.assertTrue(panel.window.winfo_exists())
            self.assertTrue(panel.gravity.winfo_ismapped())
            self.assertTrue(panel.bounce.winfo_ismapped())
            panel.data['enabled']=True
            panel.enabled.set(True)
            panel.data['bodies'].append(BodySpec(3,3).to_dict())
            panel.apply()
            self.assertTrue(studio.doc.data['physics']['enabled'])
            self.assertEqual(len(studio.doc.data['physics']['bodies']),1)
            panel.window.destroy()
        finally:
            root.destroy()

    def test_sample_map_has_real_moving_breakables(self):
        data=json.loads((ROOT/'levels/physics_showcase.json').read_text(encoding='utf-8'))
        spec=ArenaSpec.from_dict(data)
        self.assertTrue(spec.physics.enabled)
        self.assertGreaterEqual(len(spec.physics.bodies),3)
        self.assertTrue(any(b.destructible for b in spec.physics.bodies))


if __name__=='__main__':unittest.main()
