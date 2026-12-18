"""0.17.8: ballistic rocket, correct jet nose, live pooled emitters and larger HUD."""
from __future__ import annotations
import math
import ast
import random
from types import SimpleNamespace
import json
from pathlib import Path
import unittest
from PIL import Image
from game.effects.flight_paths import missile_flight,jet_flight
from game.core.state import Match,ArenaSpec
from game.network.protocol import apply_snapshot
ROOT=Path(__file__).resolve().parents[1]


class CinematicParticleFlightTests(unittest.TestCase):
    def test_missile_ends_at_authoritative_target_for_both_teams(self):
        for side in (1,-1):
            point,tangent=missile_flight(5.5,-3.5,1.,side)
            self.assertAlmostEqual(point[0],5.5)
            self.assertAlmostEqual(point[1],-3.5)
            self.assertAlmostEqual(point[2],.73)
            self.assertLess(tangent[2],-.85)

    def test_missile_climbs_then_dips_naturally(self):
        for side in (1,-1):
            first,_=missile_flight(0,0,0.,side)
            middle,_=missile_flight(0,0,.42,side)
            last,_=missile_flight(0,0,1.,side)
            self.assertGreater(middle[2],first[2]+5.)
            self.assertGreater(middle[2],last[2]+5.)
            self.assertLess(last[2],1.)

    def test_missile_tangent_matches_finite_difference(self):
        for t in (.01,.14,.38,.65,.88,.99):
            pos,direction=missile_flight(10,4,t)
            earlier=missile_flight(10,4,t-1e-4)[0]
            later=missile_flight(10,4,t+1e-4)[0]
            approx=[later[i]-earlier[i] for i in range(3)]
            mag=math.sqrt(sum(v*v for v in approx))
            self.assertGreater(sum(direction[i]*approx[i]/mag for i in range(3)),.999)

    def test_missile_is_finite_in_entire_trajectory(self):
        for progress in (i/100 for i in range(101)):
            xyz,direction=missile_flight(150,-120,progress,-1)
            self.assertTrue(all(math.isfinite(v) for v in xyz+direction))
            self.assertAlmostEqual(math.sqrt(sum(v*v for v in direction)),1.,places=6)

    def test_missile_progress_clamped_and_bad_input_rejected(self):
        self.assertEqual(missile_flight(0,0,-30),missile_flight(0,0,0))
        self.assertEqual(missile_flight(0,0,40),missile_flight(0,0,1))
        with self.assertRaises(ValueError):missile_flight(float('nan'),0,.4)
        with self.assertRaises(ValueError):missile_flight(0,0,float('inf'))

    def test_jet_fuselage_nose_points_in_positive_x_flight(self):
        first,orientation=jet_flight(20,3,0,30,7.5)
        middle,_=jet_flight(20,3,.5,30,7.5)
        last,_=jet_flight(20,3,1,30,7.5)
        self.assertEqual(orientation,(1.,0.,0.))
        self.assertLess(first[0],middle[0]);self.assertLess(middle[0],last[0])
        self.assertEqual(last[0],20.)
        self.assertEqual(first[1],last[1])

    def test_jet_trajectory_is_finite_and_ends_at_hit_location(self):
        for i in range(101):
            point,_=jet_flight(3.2,-7,i/100,21.,7.5,2)
            self.assertTrue(all(math.isfinite(v) for v in point))
        self.assertAlmostEqual(jet_flight(3.2,-7,1,21,7.5,2)[0][0],3.2)

    def test_render_source_orients_jet_and_missile_without_spinning(self):
        src=(ROOT/'game/effects/special_visual.py').read_text('utf8')
        self.assertIn('node.setH(0)',src)
        self.assertIn('self._orient_z_axis(node,direction)',src)
        self.assertNotIn('node.setH(90)',src)
        self.assertNotIn('node.setH(self.elapsed*190)',src)
        self.assertIn('source_id=eid',src)
        self.assertIn('else:  # allies and fallback',src)

    def _isolated_special_update(self,kind):
        """Test real visual-update Python control flow with a Panda-free fake."""
        tree=ast.parse((ROOT/'game/effects/special_visual.py').read_text('utf8'))
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='SpecialPowerVisuals')
        method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='update')
        scope={'jet_flight':jet_flight,'missile_flight':missile_flight,'sin':math.sin,'pi':math.pi}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[method],type_ignores=[])),
                     'game/effects/special_visual.py','exec'),scope)
        class Node:
            def __init__(self):self.position=(0.,0.,0.);self.heading=None;self.rotation=None
            def setPos(self,*pos):self.position=pos
            def setH(self,value):self.heading=value
            def setR(self,value):self.rotation=value
            def getPos(self):
                p=self.position
                return SimpleNamespace(getX=lambda:p[0],getY=lambda:p[1])
        calls=[]
        node=Node()
        actor=None
        fx=SimpleNamespace(flight_emitter=lambda *args,**kwargs:calls.append((args,kwargs)),
                           forget_flight_emitter=lambda *a:None)
        ev={'id':3,'kind':kind,'owner':1,'x':4,'y':5,'delay':.55,'duration':1.1,'index':0}
        match=SimpleNamespace(spec=SimpleNamespace(width=14,tile_size=1.9),
                              special_events=[ev],paused=False,cell_center=lambda x,y:(9.,11.))
        visual=SimpleNamespace(elapsed=0.,nodes={3:(node,actor,kind)},
             _trail_previous={},particles=fx,
             _orient_z_axis=lambda node,direction:setattr(node,'direction',direction))
        return scope['update'],visual,match,node,calls

    def test_real_special_update_keeps_jet_facing_motion(self):
        update,visual,match,node,calls=self._isolated_special_update('airstrike')
        update(visual,match,.033)
        self.assertEqual(node.heading,0)
        self.assertLess(node.position[0],9.)
        self.assertTrue(calls)
        self.assertEqual(calls[0][1]['source_id'],3)
        match.special_events[0]['delay']=0.
        update(visual,match,.033)
        self.assertAlmostEqual(node.position[0],9.)

    def test_real_special_update_follows_rocket_tangent(self):
        update,visual,match,node,calls=self._isolated_special_update('missile')
        update(visual,match,.02)
        wanted=missile_flight(9,11,.5)[0]
        self.assertTrue(all(abs(node.position[i]-wanted[i])<1e-6 for i in range(3)))
        self.assertTrue(node.direction[0]>0)
        self.assertTrue(calls)
        match.special_events[0]['delay']=0
        update(visual,match,.02)
        self.assertAlmostEqual(node.position[2],.73)
        self.assertLess(node.direction[2],-.85)

    def test_paused_special_effect_does_not_emit_unbounded_particles(self):
        update,visual,match,node,calls=self._isolated_special_update('missile')
        match.paused=True
        update(visual,match,.10)
        self.assertEqual(calls,[])

    def test_live_emitters_use_live_paths_and_alpha_bounded_pool(self):
        src=(ROOT/'game/effects/paint.py').read_text('utf8')
        self.assertIn('def flight_emitter(',src)
        self.assertIn('min(6,int(accumulated))',src)
        self.assertIn('len(self.particles)>=self.budget.sprites',src)
        self.assertIn('self.flight_clock.pop',src)
        self.assertIn("kind='plume'",src)
        self.assertIn("kind='smoke'",src)
        self.assertIn('self.particles.append(',src)

    def test_all_new_rgba_fx_textures_have_nontrivial_transparency(self):
        for name in ('cinematic_smoke','rocket_plume','ember_glow','paint_mist'):
            with self.subTest(name=name),Image.open(ROOT/'assets/textures'/f'{name}.png') as im:
                self.assertEqual(im.mode,'RGBA')
                self.assertEqual(im.size,(128,128))
                alpha=im.getchannel('A')
                self.assertEqual(alpha.getextrema()[0],0)
                self.assertGreater(alpha.getextrema()[1],150)
                self.assertEqual(im.getpixel((0,0))[3],0)

    def test_cinematic_weather_fx_use_new_textured_materials(self):
        source=(ROOT/'game/effects/cinematic.py').read_text('utf8')
        for tex in ('cinematic_smoke.png','rocket_plume.png','ember_glow.png','paint_mist.png'):
            self.assertIn(tex,source)

    def test_hud_layout_is_professional_and_compact(self):
        src=(ROOT/'game/ui/interface.py').read_text('utf8')
        self.assertIn('self.power_panel=DirectFrame',src)
        self.assertIn('layout_for(self.aspect,len(teams)==2)',src)
        self.assertIn('self.power_tooltip_panel.hide()',src)
        self.assertIn('self.select_power_category(self.power_category)',src)
        self.assertIn("(2,) if self.app.network_mode=='client'",src)
        self.assertIn('activate_power_from_hud',src)
        self.assertNotIn('self.power_status=ChangeablePersianCaption',src)
        self.assertNotIn('self.cooldowns=ChangeablePersianCaption',src)
        self.assertNotIn('self.help_compact=ChangeablePersianCaption',src)

    def _isolated_flight_emitter(self):
        """Execute the real emitter method independently of Panda3D/Tk."""
        tree=ast.parse((ROOT/'game/effects/paint.py').read_text('utf8'))
        class_node=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='PaintFX')
        methods=[n for n in class_node.body if isinstance(n,ast.FunctionDef)
                 and n.name in ('flight_emitter','forget_flight_emitter')]
        namespace={'TEAMS':{1:(.12,.76,1.,1.),2:(1.,.45,.075,1.)}}
        exec(compile(ast.fix_missing_locations(ast.Module(body=methods,type_ignores=[])),
                     'game/effects/paint.py','exec'),namespace)
        emitted=[]
        fake=SimpleNamespace(flight_clock={},flight_counter={},rng=random.Random(17),
            emit=lambda *args,**kwargs:emitted.append((args,kwargs)))
        return fake,emitted,namespace

    def test_live_rocket_emitter_produces_individual_particles(self):
        fake,emitted,ns=self._isolated_flight_emitter()
        for i in range(60):
            ns['flight_emitter'](fake,'missile',(i*.1,0,8),(i*.1+.1,0,8),
                (1.,0.,0.),1,1/60,source_id=44)
        self.assertGreaterEqual(len(emitted),40)
        self.assertLessEqual(len(emitted),44)
        self.assertTrue({'smoke','plume','ember'}.issubset({e[1]['kind'] for e in emitted}))
        self.assertTrue(all(math.isfinite(c) for e in emitted for c in e[0][:3]))
        ns['forget_flight_emitter'](fake,'missile',44)
        self.assertFalse(fake.flight_clock)

    def test_aircraft_emitter_has_lower_budget_than_rocket(self):
        fake,emitted,ns=self._isolated_flight_emitter()
        for i in range(60):
            ns['flight_emitter'](fake,'airstrike',(i*.1,0,9),(i*.1+.1,0,9),
                (1.,0.,0.),2,1/60,index=2,source_id=12)
        self.assertGreaterEqual(len(emitted),14)
        self.assertLessEqual(len(emitted),16)
        self.assertTrue(all(e[1]['kind'] in ('smoke','mist') for e in emitted))

    def test_emitter_rejects_paused_or_unrecognized_specials(self):
        fake,emitted,ns=self._isolated_flight_emitter()
        for kind,dt in (('missile',0),('airstrike',-1),('invalid',1)):
            ns['flight_emitter'](fake,kind,(0,0,0),(3,0,0),(1,0,0),1,dt)
        self.assertEqual(emitted,[])

    def test_no_change_to_host_authoritative_missile_impact(self):
        m=Match(ArenaSpec())
        self.assertIsNotNone(m.use_ability(1,'missile'))
        chosen=m.special_events[0].copy()
        replica=Match(ArenaSpec())
        apply_snapshot(replica,json.loads(json.dumps(m.snapshot())))
        self.assertEqual(chosen,replica.special_events[0])
        for _ in range(105):
            if not m.finished:m.tick(1/60,{})
        self.assertFalse(m.special_events)
        self.assertEqual(m.owner[chosen['y']][chosen['x']],1)

    def test_emitter_assets_enter_windows_game_export(self):
        src=(ROOT/'tools/game_export.py').read_text('utf8')
        self.assertIn("shutil.copytree(ROOT / 'assets', stage / 'assets')",src)
        self.assertIn('SpecialPowerVisuals(self.world,self.particles)',(ROOT/'game/app.py').read_text('utf8'))

if __name__=='__main__':unittest.main()
