"""Regression tests for the bilingual and LAN maintenance release."""
import copy
import json
import os
from pathlib import Path
import socket
import tempfile
import time
import unittest
from unittest.mock import patch

from game.core.state import ArenaSpec, Match
from game.network.protocol import decode, encode, validated_input, apply_snapshot, input_message
from game.network.lan import LanSession, LanDiscovery, discovery_advert
from game.ui.language import initialize_language, language, remember_language, saved_language, set_language, tr


class PreferencesTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path=Path(temporary.name)/'preferences'/'language.json'
        environment=patch.dict(os.environ, {'BCT_PREFERENCES_PATH':str(self.path)})
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop('BCT_LANGUAGE',None)

    def test_priority_and_persistence(self):
        self.assertEqual(initialize_language(),'fa')
        self.assertFalse(self.path.exists())
        initialize_language('en',remember=True)
        self.assertEqual(saved_language(),'en')
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8')),{'language':'en'})
        os.environ.pop('BCT_LANGUAGE')
        self.assertEqual(initialize_language(),'en')
        set_language('fa')
        self.assertEqual(initialize_language(),'fa')
        self.assertEqual(saved_language(),'en')
        self.assertEqual(initialize_language('en'),'en')

    def test_corrupted_preferences_fallback(self):
        self.path.parent.mkdir(parents=True)
        for text in ('broken JSON','[]','{"language":"xx"}','x'*5000):
            self.path.write_text(text,encoding='utf-8')
            self.assertEqual(saved_language(),'fa')

    def test_atomic_save_and_invalid_value(self):
        remember_language('en')
        with self.assertRaises(ValueError):remember_language('xx')
        self.assertEqual(saved_language(),'en')
        with patch('game.ui.language.os.replace',side_effect=OSError('read only')):
            with self.assertRaises(OSError):remember_language('fa')
        self.assertEqual(saved_language(),'en')
        self.assertEqual(list(self.path.parent.iterdir()),[self.path])

    def test_child_language_override_does_not_change_preference(self):
        remember_language('fa')
        set_language('en')
        self.assertEqual(initialize_language(),'en')
        self.assertEqual(saved_language(),'fa')

    @unittest.skipUnless(os.environ.get('BCT_BILINGUAL_GUI_TEST')=='1','Requires graphical Tk display')
    def test_live_editor_direction_and_unsaved_document_on_language_change(self):
        import tkinter as tk
        from editor.studio import Studio
        from editor.model import LevelDocument
        document=LevelDocument.blank(title='Test map')
        document.paint(3,3,'block')
        before=copy.deepcopy(document.data)
        set_language('fa')
        root=tk.Tk()
        try:
            studio=Studio(root,document=document)
            root.geometry('1280x850+0+0');root.update();time.sleep(.12);root.update()
            self.assertGreater(studio.tools_panel.winfo_x(),studio.properties_panel.winfo_x())
            self.assertTrue(all(b.winfo_ismapped() for b in studio.toolbar_buttons))
            with patch('editor.studio.messagebox.askyesno',return_value=True):
                studio.change_language('en')
            self.assertTrue(studio.restart_language)
            self.assertEqual(saved_language(),'en')
        finally:
            try:root.destroy()
            except tk.TclError:pass
        root=tk.Tk()
        try:
            studio2=Studio(root,document=studio.doc)
            root.geometry('1280x850+0+0');root.update();time.sleep(.12);root.update()
            self.assertLess(studio2.tools_panel.winfo_x(),studio2.properties_panel.winfo_x())
            self.assertTrue(all(b.winfo_ismapped() for b in studio2.toolbar_buttons))
            self.assertEqual(studio2.doc.data,before)
            self.assertTrue(studio2.doc.dirty)
            self.assertTrue(studio2.doc.undo())
        finally:root.destroy()


class ProtocolMaintenance(unittest.TestCase):
    def test_ambiguous_and_nonfinite_json(self):
        for frame in (b'{"type":"input","dx":NaN}',b'{"type":"input","dx":1e999}',
                      b'{"type":"input","dx":0,"dx":1}',b'{"type":"input","nested":{"x":1,"x":2}}',
                      b'{"type":"input","nested":'+b'['*2000+b'0'+b']'*2000+b'}', b'\xff'):
            with self.subTest(frame=frame[:50]),self.assertRaises(ValueError):decode(frame)

    def test_bomb_flag_and_huge_direction(self):
        for value in (1,'false',None,[]):
            with self.assertRaises(ValueError):validated_input({'type':'input','bomb':value})
        with self.assertRaises(ValueError):validated_input({'type':'input','dx':10**500})
        self.assertEqual(validated_input(input_message(1,0,True)),(1.,0.,True))

    def test_all_late_errors_leave_snapshot_unchanged(self):
        host=Match(ArenaSpec())
        host.tick(.1,{1:(1,0)})
        host._claim(4,4,1)
        canonical=decode(encode({'type':'snapshot','state':host.snapshot()}))['state']
        cases=({'wave_number':-1},{'hazards':[{}]},{'winner':True},
               {'power_cooldown':{'1':{'spray':-1}}},{'traps':[{}]},
               {'pad_cooldown':{'99,99':0}},{'bomb_cooldown':{'1':float('nan')}},
               {'finished':'false'},{'players':[]},{'scores':{'1':1.5,'2':1}})
        for values in cases:
            peer=Match(ArenaSpec());before=copy.deepcopy(peer.snapshot())
            with self.subTest(values=values),self.assertRaises(ValueError):
                apply_snapshot(peer,{**canonical,**values})
            self.assertEqual(peer.snapshot(),before)
        apply_snapshot(peer,canonical)
        self.assertEqual(peer.owner,host.owner)
        self.assertEqual(peer.score,host.score)

    def test_direct_snapshot_integer_keys_preserve_powers(self):
        host=Match(ArenaSpec());host.use_ability(1,'shield')
        peer=Match(ArenaSpec())
        apply_snapshot(peer,host.snapshot())
        self.assertEqual(peer.power_cooldown,host.power_cooldown)
        self.assertEqual(peer.shield_left,host.shield_left)

    def test_role_spoof_rejected_without_internal_notification(self):
        host=LanSession('host');client=LanSession('client')
        for session in (host,client):
            for name in ('peer_joined','peer_left','connected','error','disconnected','listening'):
                with self.assertRaises(ValueError):session._wire_event({'type':name})
            self.assertEqual(session.poll(),[])
        with self.assertRaises(ValueError):host._wire_event({'type':'snapshot'})
        with self.assertRaises(ValueError):client._wire_event({'type':'input'})
        host._wire_event(input_message(1,0))
        self.assertEqual(host.poll()[0]['type'],'input')

    def test_disconnected_frames_cleared(self):
        host=LanSession('host')
        host.send({'type':'start'})
        self.assertTrue(host.outgoing.empty())
        host._set_connected(True);host.send({'type':'snapshot'})
        self.assertFalse(host.outgoing.empty())
        host._set_connected(False)
        self.assertTrue(host.outgoing.empty())

    def test_discovery_limits_and_prunes(self):
        for advert in (b'[]', b'null', b'{"magic":"BCT-LAN","version":3,"port":true}',
            b'{"magic":"BCT-LAN","version":3,"port":"39240"}',b'{"magic":"BCT-LAN","version":3,"port":70000}'):
            with self.assertRaises(ValueError):discovery_advert(advert)
        self.assertEqual(discovery_advert(b'{"magic":"BCT-LAN","version":3,"port":39240}'),39240)
        scan=LanDiscovery()
        with patch('game.network.lan.time.monotonic',return_value=10.):
            for i in range(220):scan._remember(f'192.0.2.{i}',39240)
            self.assertLessEqual(len(scan.hosts()),128)
        with patch('game.network.lan.time.monotonic',return_value=15.):
            self.assertEqual(scan.hosts(),{})
            self.assertEqual(scan.matches,{})

    def test_real_reconnect_after_spoof(self):
        def wait(session,name,timeout=4):
            deadline=time.monotonic()+timeout
            while time.monotonic()<deadline:
                for event in session.poll():
                    if event.get('type')==name:return event
                time.sleep(.015)
            self.fail('Timed out waiting for '+name)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        host=LanSession('host',port=port,discovery=False).start()
        guests=[]
        try:
            wait(host,'listening')
            guest=LanSession('client',port=port,discovery=False).start();guests.append(guest)
            wait(host,'peer_joined');wait(guest,'connected')
            guest.send({'type':'peer_left','message':'forged'})
            event=wait(host,'peer_left')
            self.assertIn('Unexpected LAN message',event['message'])
            self.assertFalse(host.connected)
            self.assertEqual(len(host._sockets),1)
            guest2=LanSession('client',port=port,discovery=False).start();guests.append(guest2)
            wait(host,'peer_joined');wait(guest2,'connected')
            guest2.send(input_message(1,0))
            self.assertEqual(validated_input(wait(host,'input')),(1.,0.,False))
        finally:
            for guest in guests:guest.stop()
            host.stop()
