"""Version 0.11: deterministic ready-room, diagnostics and graphics regression."""
from __future__ import annotations
import json
import socket
import time
from game.network.lan import LanSession
from pathlib import Path
import tempfile
import unittest
from game.network.ready import RoomReady, checked_ready
from game.network.protocol import encode, decode
from game.core.benchmark import FrameTiming

ROOT=Path(__file__).resolve().parents[1]


class LanReadyTests(unittest.TestCase):
    def test_room_starts_unready(self):
        room=RoomReady()
        self.assertFalse(room.host)
        self.assertFalse(room.guest)
        self.assertFalse(room.can_start(True))

    def test_host_alone_cannot_start(self):
        room=RoomReady();room.set_host(True)
        self.assertFalse(room.can_start(True))

    def test_guest_alone_cannot_start(self):
        room=RoomReady();room.set_guest(True)
        self.assertFalse(room.can_start(True))

    def test_disconnected_room_never_starts(self):
        room=RoomReady(True,True)
        self.assertFalse(room.can_start(False))

    def test_both_ready_and_connected_starts(self):
        room=RoomReady();room.set_host(True);room.set_guest(True)
        self.assertTrue(room.can_start(True))

    def test_guest_left_clears_only_guest_ready(self):
        room=RoomReady(True,True);room.reset_guest()
        self.assertTrue(room.host)
        self.assertFalse(room.guest)
        self.assertFalse(room.can_start(True))

    def test_unready_after_ready_clears_gate(self):
        room=RoomReady(True,True);room.set_guest(False)
        self.assertFalse(room.can_start(True))
        room.set_guest(True);room.set_host(False)
        self.assertFalse(room.can_start(True))

    def test_ready_values_are_strict_booleans(self):
        for bad in (1,0,'true',None,[],{},float('nan')):
            with self.subTest(value=bad),self.assertRaises(ValueError):
                checked_ready(bad)

    def test_ready_state_roundtrip_over_real_frame_protocol(self):
        source=RoomReady(True,False)
        message=decode(encode(source.snapshot()).removesuffix(b'\n'))
        dest=RoomReady();dest.receive_snapshot(message)
        self.assertEqual((dest.host,dest.guest),(True,False))
        self.assertFalse(dest.can_start(True))

    def test_broken_snapshot_never_mutates_valid_room(self):
        room=RoomReady(True,False)
        for msg in ({'type':'lobby_ready_state','host_ready':0,'guest_ready':True},
                    {'type':'lobby_ready_state','host_ready':False,'guest_ready':'yes'},
                    {'type':'input','host_ready':False,'guest_ready':True}):
            with self.subTest(msg=msg),self.assertRaises(ValueError):
                room.receive_snapshot(msg)
            self.assertEqual((room.host,room.guest),(True,False))

    def test_app_enforces_host_gate_not_only_display(self):
        text=(ROOT/'game/app.py').read_text(encoding='utf-8')
        start=text[text.index('    def host_begin_match(self):'):text.index('    def _network_events(self):')]
        self.assertIn('self.lan_ready.can_start(self.peer_connected)',start)
        self.assertIn("self.net.send({'type':'start'",start)
        self.assertIn("name=='ready' and self.network_mode=='host'",text)
        self.assertIn("name=='lobby_ready_state' and self.network_mode=='client'",text)

    def test_two_actual_loopback_peers_exchange_ready_messages(self):
        probe=socket.socket()
        probe.bind(('127.0.0.1',0))
        port=probe.getsockname()[1]
        probe.close()
        host=LanSession('host',port=port,discovery=False).start()
        guest=None
        def await_type(session,desired):
            deadline=time.monotonic()+3.
            while time.monotonic()<deadline:
                for frame in session.poll():
                    if frame.get('type')=='error':raise AssertionError(frame)
                    if frame.get('type')==desired:return frame
                time.sleep(.01)
            raise AssertionError('LAN timed out: '+desired)
        try:
            await_type(host,'listening')
            guest=LanSession('client',host='127.0.0.1',port=port,discovery=False).start()
            await_type(host,'peer_joined')
            await_type(guest,'connected')
            room=RoomReady()
            room.set_host(True)
            host.send(room.snapshot())
            snapshot=await_type(guest,'lobby_ready_state')
            guest_room=RoomReady()
            guest_room.receive_snapshot(snapshot)
            self.assertFalse(guest_room.can_start(True))
            guest.send({'type':'ready','value':True})
            command=await_type(host,'ready')
            room.set_guest(checked_ready(command['value']))
            self.assertTrue(room.can_start(True))
            host.send(room.snapshot())
            guest_room.receive_snapshot(await_type(guest,'lobby_ready_state'))
            self.assertTrue(guest_room.can_start(True))
        finally:
            if guest:guest.stop()
            host.stop()

    def test_guest_readiness_does_not_override_host(self):
        app=(ROOT/'game/app.py').read_text(encoding='utf-8')
        handler=app[app.index("elif name=='ready' and self.network_mode=='host'"):app.index("elif name=='lobby_ready_state'")]
        self.assertIn('self.lan_ready.set_guest(',handler)
        self.assertNotIn('self.lan_ready.set_host(',handler)

    def test_lobby_ready_controls_are_persian(self):
        ui=(ROOT/'game/ui/interface.py').read_text(encoding='utf-8')
        self.assertIn('برای شروع، هر دو بازیکن باید آماده باشند',ui)
        self.assertIn('لغو آمادگی',ui)
        self.assertIn('آماده‌ام',ui)


class PerformanceTests(unittest.TestCase):
    def test_60_hz_average_and_percentile(self):
        p=FrameTiming();p.start()
        for _ in range(600):p.sample(1/60)
        s=p.summary()
        self.assertEqual(s['frames'],600)
        self.assertAlmostEqual(s['avg_fps'],60.,places=1)
        self.assertAlmostEqual(s['p95_frame_ms'],16.67,places=1)

    def test_slow_frame_reduces_one_percent_low(self):
        p=FrameTiming();p.start()
        for _ in range(99):p.sample(1/60)
        p.sample(.1)
        s=p.summary()
        self.assertLess(s['low_1pct_fps'],s['avg_fps'])
        self.assertAlmostEqual(s['max_frame_ms'],100.)

    def test_sample_validation_and_stop(self):
        p=FrameTiming();p.sample(.02)
        self.assertEqual(p.summary()['frames'],0)
        p.start()
        for value in (0,-.01,1.1,float('nan'),float('inf')):p.sample(value)
        p.sample(.02)
        p.stop();p.sample(.02)
        self.assertEqual(p.summary()['frames'],1)

    def test_capacity_never_grows_unbounded(self):
        p=FrameTiming(60);p.start()
        for _ in range(1000):p.sample(.01)
        self.assertEqual(len(p.frame_seconds),60)
        p.start();self.assertEqual(p.summary()['frames'],0)

    def test_empty_summary_has_no_fake_fps(self):
        s=FrameTiming().summary()
        self.assertEqual(s['frames'],0)
        self.assertIsNone(s['avg_fps'])

    def test_atomic_json_export(self):
        p=FrameTiming();p.start()
        for _ in range(120):p.sample(.02)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'stats.json'
            p.save(path,quality='high',level_name='میدان بقا',resolution=(1280,720))
            info=json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(info['quality'],'high')
            self.assertEqual(info['frames'],120)
            self.assertEqual(info['resolution'],[1280,720])
            self.assertNotIn('gpu_fps',info)
            self.assertFalse(path.with_suffix('.json.tmp').exists())

    def test_export_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=FrameTiming()
            for kw in ({'quality':'ultra','level_name':'a','resolution':(100,100)},
                       {'quality':'high','level_name':'a','resolution':('100',100)},
                       {'quality':'high','level_name':'a'*81,'resolution':(100,100)}):
                with self.assertRaises(ValueError):p.save(Path(tmp)/'x.json',**kw)

    def test_frame_recording_key_shortcuts_exist(self):
        text=(ROOT/'game/app.py').read_text(encoding='utf-8')
        for action in ('self._toggle_fps','self._toggle_frame_recording','self._save_frame_report'):
            self.assertIn(action,text)
        self.assertIn("self.frame_timing.sample(real_dt)",text)


class VisualQualityTests(unittest.TestCase):
    def test_balanced_does_not_request_shadows(self):
        src=(ROOT/'game/territory/arena.py').read_text(encoding='utf-8')
        self.assertIn('budget=shadow_budget(',src)
        self.assertIn('if budget.enabled:',src)
        self.assertIn('sun.setShadowCaster(True,budget.map_size,budget.map_size)',src)
        self.assertIn('self.shadow_active=False',src)
        self.assertIn('sun.getLens().setFilmSize',src)

    def test_robot_helmet_has_independent_motion(self):
        src=(ROOT/'game/player/robot.py').read_text(encoding='utf-8')
        self.assertIn('helmet-gimbal',src)
        self.assertIn("self.helmet.setP(pose['head'])",src)
        self.assertIn("self.pose.setH(model_heading(self.last_heading))",src)

    def test_polished_material_keeps_specular_fallback(self):
        src=(ROOT/'game/player/robot.py').read_text(encoding='utf-8')
        profiles=(ROOT/'game/territory/material_profiles.py').read_text(encoding='utf-8')
        self.assertIn("configure_material(self.armor_material,'ceramic',tier)",src)
        self.assertIn("configure_material(self.visor_material,'visor',tier)",src)
        self.assertIn('material.setSpecular(p.specular)',profiles)
        self.assertIn('material.setShininess(p.shininess)',profiles)

    def test_windows_builder_runs_high_quality_graphics_smoke(self):
        code=(ROOT/'tools/windows_builder.py').read_text(encoding='utf-8')
        self.assertIn('smoke_test_high_quality(log)',code)
        self.assertIn("'--graphics-quality','high'",code)
        main=(ROOT/'main.py').read_text(encoding='utf-8')
        self.assertIn('args.graphics_quality',main)

    def test_legacy_maps_are_all_preserved(self):
        for name in ('island01','storm_arena','neon_city','prism_gardens','survival_arena'):
            self.assertTrue((ROOT/'levels'/f'{name}.json').is_file())

if __name__=='__main__':unittest.main()
