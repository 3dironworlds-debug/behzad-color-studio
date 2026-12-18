"""Host-authoritative two-PC LAN transport, no cloud or external server.

TCP reliable newline-delimited versioned frames; one guest maximum. A UDP
broadcast beacon advertises the host on normal switched home networks. Only
one daemon networking thread owns each session socket; Panda3D/UI is touched
exclusively by the game main thread through a bounded queue. Never unpickle.
"""
from __future__ import annotations
from collections import deque
import json
import queue
import select
import socket
import threading
import time
from game.network.protocol import (MAGIC,VERSION,PORT,DISCOVERY_PORT,
                                   MAX_FRAME,encode,decode)


# Internal transport notifications must never be accepted from the wire.
# The two verification messages belong to the existing loopback diagnostic.
_GUEST_MESSAGES=frozenset(('input','ready','verified','ping'))
_HOST_MESSAGES=frozenset(('start','snapshot','lobby_ready_state','special_fx',
                         'grenade_fx','ability_fx','interaction_fx','verification_complete','ping'))
_DISCOVERY_LIMIT=128
_DISCOVERY_TTL=4.0


def discovery_advert(data):
    advert=json.loads(data)
    if not isinstance(advert,dict) or advert.get('magic')!=MAGIC or type(advert.get('version')) is not int or advert['version']!=VERSION:
        raise ValueError('Invalid discovery advertisement')
    port=advert.get('port',PORT)
    if type(port) is not int or not 1<=port<=65535:
        raise ValueError('Invalid discovery port')
    return port


class LanSession:
    def __init__(self,role,*,host='127.0.0.1',port=PORT,discovery=True,player_name='Guest'):
        if role not in ('host','client'):raise ValueError('role host/client')
        if not 1<=int(port)<=65535:raise ValueError('Invalid LAN port')
        self.role=role;self.host=host;self.port=int(port)
        self.discovery=bool(discovery)
        self.player_name=str(player_name)[:40]
        self.events=queue.Queue(maxsize=512)
        self.outgoing=queue.Queue(maxsize=128)
        self._stop=threading.Event()
        self.connected=False
        self._thread=None
        self._sockets=[]
        self._session_lock=threading.Lock()
        self._prefetch=bytearray()
        self._metrics_lock=threading.Lock()
        self._bytes_in=0
        self._bytes_out=0
        self._frames_in=0
        self._frames_out=0
        self._last_receive=0.0

    def diagnostics(self):
        """Thread-safe transport counters for the in-game LAN status display."""
        with self._metrics_lock:
            age=(max(0.,time.monotonic()-self._last_receive)
                 if self._last_receive else None)
            return {'connected':self.connected,'role':self.role,
                    'bytes_received':self._bytes_in,'bytes_sent':self._bytes_out,
                    'frames_received':self._frames_in,'frames_sent':self._frames_out,
                    'seconds_since_rx':age}

    def _received(self,frame):
        with self._metrics_lock:
            self._bytes_in+=len(frame)+1
            self._frames_in+=1
            self._last_receive=time.monotonic()

    def _sent(self,amount,complete=False):
        with self._metrics_lock:
            self._bytes_out+=amount
            if complete:self._frames_out+=1

    def start(self):
        if self._thread is not None:raise RuntimeError('Session started')
        self._thread=threading.Thread(target=self._worker,daemon=True,name='BCT-LAN-'+self.role)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        with self._session_lock:
            sockets=list(self._sockets)
        for sock in sockets:
            try:sock.shutdown(socket.SHUT_RDWR)
            except OSError:pass
            try:sock.close()
            except OSError:pass
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1.2)
        self._set_connected(False)

    def poll(self,limit=48):
        result=[]
        for _ in range(limit):
            try:result.append(self.events.get_nowait())
            except queue.Empty:break
        return result

    def send(self,data):
        packed=encode(data)
        with self._session_lock:
            if self._stop.is_set() or not self.connected:return
            try:self.outgoing.put_nowait(packed)
            except queue.Full:
                # Keep the existing bounded non-blocking gameplay policy.
                try:self.outgoing.get_nowait()
                except queue.Empty:pass
                try:self.outgoing.put_nowait(packed)
                except queue.Full:pass

    def _set_connected(self,value):
        with self._session_lock:
            self.connected=value
            # A new peer must never receive the former peer's queued frames.
            if not value:
                while True:
                    try:self.outgoing.get_nowait()
                    except queue.Empty:break

    def _wire_event(self,payload):
        allowed=_GUEST_MESSAGES if self.role=='host' else _HOST_MESSAGES
        name=payload['type']
        if name not in allowed:raise ValueError('Unexpected LAN message for peer role')
        if name!='ping':self._event(payload)

    def _event(self,data):
        try:self.events.put_nowait(data)
        except queue.Full:
            try:self.events.get_nowait()
            except queue.Empty:pass
            try:self.events.put_nowait(data)
            except queue.Full:pass

    def _worker(self):
        try:
            if self.role=='host':self._host_loop()
            else:self._client_loop()
        except (OSError,TimeoutError,ValueError,ConnectionError) as exc:
            if not self._stop.is_set():self._event({'type':'error','message':str(exc)})
        finally:
            self._set_connected(False)
            with self._session_lock:
                sockets=list(self._sockets)
                self._sockets.clear()
            for sock in sockets:
                try:sock.close()
                except OSError:pass
            self._event({'type':'disconnected'})

    def _register(self,sock):
        with self._session_lock:
            if self._stop.is_set():
                sock.close()
                raise ConnectionError('LAN session stopped')
            self._sockets.append(sock)
        return sock

    def _forget(self,sock):
        with self._session_lock:
            if sock in self._sockets:self._sockets.remove(sock)
        try:sock.close()
        except OSError:pass

    def _host_loop(self):
        listener=self._register(socket.socket(socket.AF_INET,socket.SOCK_STREAM))
        listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        listener.bind(('',self.port));listener.listen(1);listener.settimeout(.3)
        self._event({'type':'listening','port':self.port})
        beacon=None
        if self.discovery:
            beacon=self._register(socket.socket(socket.AF_INET,socket.SOCK_DGRAM))
            beacon.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1)
        next_beacon=0.
        while not self._stop.is_set():
            if beacon and time.monotonic()>=next_beacon:
                payload=json.dumps({'magic':MAGIC,'version':VERSION,'port':self.port,
                                    'name':'Behzad Color Territory'}).encode('utf-8')
                try:beacon.sendto(payload,('255.255.255.255',DISCOVERY_PORT))
                except OSError:pass  # Some Wi-Fi APs block broadcast; manual IP remains available.
                next_beacon=time.monotonic()+1.0
            try:conn,peer=listener.accept()
            except socket.timeout:continue
            conn=self._register(conn)
            joined=False
            reason='Guest disconnected'
            try:
                conn.settimeout(5.)
                greeting=self._recv_one(conn)
                if greeting.get('type')!='hello' or greeting.get('magic')!=MAGIC or type(greeting.get('version')) is not int or greeting['version']!=VERSION:
                    raise ValueError('Client protocol version mismatch')
                conn.sendall(encode({'type':'welcome','version':VERSION,'player':2}))
                conn.settimeout(.25)
                self._set_connected(True)
                joined=True
                self._event({'type':'peer_joined','address':peer[0],
                             'name':str(greeting.get('name','Guest'))[:40]})
                self._connected_loop(conn)
            except (OSError,ValueError,ConnectionError,TimeoutError) as exc:
                reason=str(exc)
            finally:
                self._set_connected(False)
                self._prefetch.clear()
                self._forget(conn)
                if joined and not self._stop.is_set():
                    self._event({'type':'peer_left','message':reason})

    def _client_loop(self):
        conn=self._register(socket.create_connection((self.host,self.port),timeout=5.))
        conn.settimeout(5.)
        conn.sendall(encode({'type':'hello','magic':MAGIC,'version':VERSION,'name':self.player_name}))
        welcome=self._recv_one(conn)
        if welcome.get('type')!='welcome' or type(welcome.get('version')) is not int or welcome['version']!=VERSION or type(welcome.get('player')) is not int or welcome['player']!=2:
            raise ValueError('Unsupported host protocol')
        self._set_connected(True)
        self._event({'type':'connected','address':self.host})
        conn.settimeout(.25)
        self._connected_loop(conn)

    def _recv_one(self,conn):
        buf=bytearray()
        deadline=time.monotonic()+5.
        while b'\n' not in buf:
            remaining=deadline-time.monotonic()
            if remaining<=0:raise TimeoutError('LAN handshake timed out')
            conn.settimeout(remaining)
            part=conn.recv(4096)
            if not part:raise ConnectionError('Peer closed the socket')
            buf.extend(part)
            if len(buf)>MAX_FRAME and b'\n' not in buf:raise ValueError('Oversize LAN frame')
        frame,_,tail=buf.partition(b'\n')
        self._prefetch=bytearray(tail)
        self._received(frame)
        return decode(bytes(frame))

    def _connected_loop(self,conn):
        buffer=bytearray(self._prefetch);self._prefetch.clear();last_rx=time.monotonic();last_beat=0.
        pending=deque()
        while not self._stop.is_set():
            while b'\n' in buffer:
                line,_,tail=buffer.partition(b'\n');buffer=bytearray(tail)
                payload=decode(bytes(line))
                self._wire_event(payload)
                self._received(line)
                last_rx=time.monotonic()
            now=time.monotonic()
            if now-last_rx>9:raise TimeoutError('LAN connection timed out')
            if now-last_beat>2 and len(pending)<40:
                pending.append(encode({'type':'ping'}));last_beat=now
            while len(pending)<40:
                try:pending.append(self.outgoing.get_nowait())
                except queue.Empty:break
            # Snapshot packets may be larger than a single socket send.
            read_ready,write_ready,_=select.select([conn],[conn] if pending else [],[],.07)
            if read_ready:
                part=conn.recv(65536)
                if not part:raise ConnectionError('Peer disconnected')
                buffer.extend(part)
                if len(buffer)>MAX_FRAME+65536:raise ValueError('Excessive socket input')
                while b'\n' in buffer:
                    line,_,tail=buffer.partition(b'\n');buffer=bytearray(tail)
                    payload=decode(bytes(line))
                    self._wire_event(payload)
                    self._received(line)
                    last_rx=time.monotonic()
                if len(buffer)>MAX_FRAME:raise ValueError('Oversize LAN frame')
            if write_ready and pending:
                payload=pending[0]
                sent=conn.send(payload)
                if sent<=0:raise ConnectionError('Unable to send')
                self._sent(sent, sent==len(payload))
                if sent==len(payload):pending.popleft()
                else:pending[0]=payload[sent:]


def local_ipv4_addresses():
    """Best-effort private LAN addresses; never contacts an Internet server."""
    results=set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET):
            address=info[4][0]
            if address and not address.startswith('127.'):results.add(address)
    except OSError:pass
    # UDP connect chooses a local interface without transmitting any packet.
    try:
        sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        try:
            sock.connect(('192.0.2.1',9))
            address=sock.getsockname()[0]
            if address and not address.startswith('127.'):results.add(address)
        finally:sock.close()
    except OSError:pass
    return sorted(results)


class LanDiscovery:
    """Nonblocking UDP beacon listener; does not open/modify Panda3D UI."""
    def __init__(self,port=DISCOVERY_PORT):
        self.port=port
        self.matches={}
        self._lock=threading.Lock()
        self._stop=threading.Event()
        self._thread=None

    def start(self):
        self._thread=threading.Thread(target=self._work,daemon=True,name='BCT-DISCOVERY')
        self._thread.start();return self

    def _work(self):
        sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            sock.bind(('',self.port));sock.settimeout(.5)
            while not self._stop.is_set():
                try:data,from_addr=sock.recvfrom(1024)
                except socket.timeout:continue
                try:
                    port=discovery_advert(data)
                    self._remember(from_addr[0],port)
                except (ValueError,TypeError,UnicodeDecodeError,RecursionError,OverflowError):continue
        except OSError:pass  # Manual IP remains available when multicast/broadcast blocked.
        finally:sock.close()

    def _prune(self,now):
        for addr,(_,stamp) in list(self.matches.items()):
            if now-stamp>=_DISCOVERY_TTL:del self.matches[addr]

    def _remember(self,address,port):
        now=time.monotonic()
        with self._lock:
            self._prune(now)
            if address not in self.matches and len(self.matches)>=_DISCOVERY_LIMIT:
                oldest=min(self.matches,key=lambda addr:self.matches[addr][1])
                del self.matches[oldest]
            self.matches[address]=(port,now)

    def hosts(self):
        with self._lock:
            self._prune(time.monotonic())
            return {addr:port for addr,(port,_) in self.matches.items()}

    def stop(self):
        self._stop.set()
        if self._thread:self._thread.join(timeout=1.)
