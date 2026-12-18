"""Small opt-in TCP diagnostics for two PCs on the same local network.

Runs separately from the game on port 39245, without using game sessions or
writing peer IPs to diagnostic files. This tests reachability and socket RTT,
NOT successful two-player game state synchronization.
"""
from __future__ import annotations
from collections import deque
import json
import math
import socket
import statistics
import time

PORT = 39245
MAX_LINE = 2048


def _line(sock):
    payload=bytearray()
    while len(payload)<MAX_LINE:
        part=sock.recv(1)
        if not part:raise ConnectionError('Connection closed before complete response')
        if part==b'\n':break
        payload.extend(part)
    else:
        raise ValueError('Network diagnostic frame is too long')
    try:return json.loads(payload.decode('utf-8'))
    except (UnicodeError,json.JSONDecodeError) as exc:raise ValueError('Invalid network diagnostic message') from exc


def _send(sock,data):
    message=json.dumps(data,separators=(',',':'),ensure_ascii=False).encode('utf-8')
    if len(message)>MAX_LINE:raise ValueError('Diagnostic message exceeds limit')
    sock.sendall(message+b'\n')


def serve_one(*,port=PORT,timeout=45.,bind='0.0.0.0'):
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError('Port must be 1024..65535')
    if not 1 <= timeout <= 120:raise ValueError('Invalid timeout')
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        server.bind((bind,port))
        server.listen(1)
        server.settimeout(timeout)
        connection,_=server.accept()
        with connection:
            connection.settimeout(min(timeout,6.0))
            count=0
            while count<100:
                try:message=_line(connection)
                except ConnectionError:break
                if type(message) is not dict or type(message.get('seq')) is not int:
                    raise ValueError('Invalid probe frame')
                if message.get('type') != 'bct_probe':
                    raise ValueError('Unsupported diagnostic frame')
                _send(connection,{'type':'bct_probe_reply','seq':message['seq']})
                count+=1
            return count


def probe(host, *, port=PORT, count=12, timeout=5.):
    if not isinstance(host,str) or not host.strip() or len(host)>253:
        raise ValueError('Host IP is required')
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError('Invalid TCP port')
    if type(count) is not int or not 3 <= count <= 60:
        raise ValueError('Use 3..60 samples')
    if not 1 <= timeout <= 15:raise ValueError('Invalid timeout')
    results=[]
    with socket.create_connection((host,port),timeout=timeout) as connection:
        connection.settimeout(timeout)
        for sequence in range(count):
            start=time.perf_counter()
            _send(connection,{'type':'bct_probe','seq':sequence})
            reply=_line(connection)
            rtt=(time.perf_counter()-start)*1000.
            if reply != {'type':'bct_probe_reply','seq':sequence}:
                raise ValueError('LAN reply did not match request')
            results.append(rtt)
    return {
        'format':'BCT-LAN-PROBE-1','samples':count,
        'average_rtt_ms':round(statistics.mean(results),2),
        'median_rtt_ms':round(statistics.median(results),2),
        'max_rtt_ms':round(max(results),2),
        'note':'TCP round-trip on separate probe port, not gameplay latency. This does not test game synchronization.'
    }
