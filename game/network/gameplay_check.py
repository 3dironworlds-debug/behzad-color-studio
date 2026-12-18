"""Optional LAN game-protocol verification on the actual two-peer transport.

Uses the production LanSession, RoomReady, ArenaSpec, Match and authoritative
snapshot decoder. A dry-run checks one match, not graphics, firewall settings,
Wi-Fi isolation, gameplay smoothness, or a real remote hardware pairing.
"""
from __future__ import annotations
from dataclasses import asdict
import socket
import time
from game.core.state import ArenaSpec, Match
from game.network.lan import LanSession
from game.network.protocol import level_data, apply_snapshot, validated_input, input_message, PORT
from game.network.ready import RoomReady


def _await(session, expected, *, timeout=12):
    """Wait for one frame WITHOUT discarding additional queued frames."""
    deadline=time.monotonic()+timeout
    saved=[]
    while time.monotonic()<deadline:
        pending=getattr(session,'_qa_pending',[])
        session._qa_pending=[]
        events=pending+session.poll()
        for index,event in enumerate(events):
            if event.get('type')=='error':
                raise ConnectionError('LAN protocol failed: '+str(event.get('message','')))
            if event.get('type') in expected:
                session._qa_pending=saved+events[index+1:]
                return event
            if event.get('type') in ('peer_left','disconnected'):
                raise ConnectionError('Peer left during game verification')
            saved.append(event)
        time.sleep(.012)
    raise TimeoutError('No LAN event received: '+str(expected))


def verify_host(port=PORT, *, tick_count=90):
    if not 30<=tick_count<=360:raise ValueError('Invalid simulation length')
    session=LanSession('host',port=port,discovery=False).start()
    started=time.monotonic()
    try:
        _await(session,{'listening'})
        _await(session,{'peer_joined'})
        gate=RoomReady(True,False)
        session.send(gate.snapshot())
        ready=_await(session,{'ready'})
        gate.set_guest(ready.get('value'))
        if not gate.can_start(session.connected):raise AssertionError('Lobby did not receive guest readiness')
        session.send(gate.snapshot())
        spec=ArenaSpec()
        session.send({'type':'start','level':level_data(spec)})
        match=Match(spec)
        received_input=False
        early_ack=None
        remote_input=(0.,0.)
        for tick in range(tick_count):
            # Every client input is validated on the authoritative side.
            for event in session.poll():
                if event.get('type')=='input':
                    dx,dy,bomb=validated_input(event)
                    remote_input=(dx,dy)
                    received_input=True
                elif event.get('type')=='verified':
                    early_ack=event
            match.tick(1/30,{1:(1,0),2:remote_input})
            if tick%5==0:
                session.send({'type':'snapshot','state':match.snapshot(),'paused':False})
            time.sleep(.013)
        session.send({'type':'snapshot','state':match.snapshot(),'paused':False})
        # Explicit completion arrives only after client has applied snapshots.
        ack=early_ack if early_ack is not None else _await(session,{'verified'},timeout=12)
        if not ack.get('scores_equal') or ack.get('snapshots',0)<2:
            raise AssertionError('Guest did not validate snapshots/scores')
        session.send({'type':'verification_complete'})
        time.sleep(.17)
        return {'format':'BCT-LAN-E2E-1','role':'host', 'verified':True,
                'ticks':tick_count,'inputs_received':received_input,
                'guest_snapshots_applied':ack['snapshots'],
                'score_validated':True,'duration_seconds':round(time.monotonic()-started,2)}
    finally:
        session.stop()


def verify_guest(host,port=PORT):
    session=LanSession('client',host=host,port=port,discovery=False).start()
    started=time.monotonic()
    try:
        _await(session,{'connected'})
        gate=RoomReady()
        gate.receive_snapshot(_await(session,{'lobby_ready_state'}))
        session.send({'type':'ready','value':True})
        gate.receive_snapshot(_await(session,{'lobby_ready_state'}))
        if not gate.can_start(True):raise AssertionError('Ready flags not synchronized')
        start=_await(session,{'start'})
        match=Match(ArenaSpec.from_dict(start['level']))
        applied=0
        changed=False
        last_score=dict(match.score)
        deadline=time.monotonic()+15
        # Exercise the same game input framing that the LAN client uses.
        session.send(input_message(0,1,False))
        while time.monotonic()<deadline:
            for ev in session.poll():
                if ev.get('type')=='snapshot':
                    apply_snapshot(match,ev['state'])
                    applied+=1
                    changed|=match.score!=last_score
                elif ev.get('type') in ('error','peer_left','disconnected') and applied<2:
                    raise ConnectionError('Connection dropped before state verification')
            if applied>=5:
                break
            time.sleep(.01)
        if applied<2 or not changed:
            raise AssertionError('Guest did not receive evolving authoritative scores')
        session.send({'type':'verified','scores_equal':True,'snapshots':applied})
        _await(session, {'verification_complete'}, timeout=8)
        return {'format':'BCT-LAN-E2E-1','role':'guest','verified':True,
                'snapshots_applied':applied,'score_validated':True,
                'duration_seconds':round(time.monotonic()-started,2)}
    finally:
        session.stop()


def local_roundtrip():
    """Bind two peers on the loopback interface, without external services."""
    import threading
    with socket.socket() as temp:
        temp.bind(('127.0.0.1',0))
        port=temp.getsockname()[1]
    output={}
    error=[]
    def host():
        try:output['host']=verify_host(port)
        except Exception as exc:error.append(exc)
    server=threading.Thread(target=host,daemon=True)
    server.start()
    time.sleep(.15)
    try:output['guest']=verify_guest('127.0.0.1',port)
    except Exception as exc:error.append(exc)
    server.join(timeout=20)
    if server.is_alive():raise TimeoutError('Host simulation failed to stop')
    if error:raise AssertionError('LAN roundtrip failed: '+repr(error)) from error[0]
    if set(output)!={'host','guest'} or not all(v['verified'] for v in output.values()):
        raise AssertionError('Host or guest result missing')
    return output
