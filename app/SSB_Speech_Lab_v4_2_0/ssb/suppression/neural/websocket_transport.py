"""Same-origin WebSocket for the ordered neural stream, using wsproto framing."""
from __future__ import annotations
import json
import struct
import time
from urllib.parse import parse_qs
from wsproto import WSConnection, ConnectionType
from wsproto.events import AcceptConnection, BytesMessage, TextMessage, Ping, CloseConnection
from wsproto.utilities import RemoteProtocolError
from ssb.support.router import ROUTER
from ssb.suppression.neural.sessions import NEURAL_SESSION_LOCK, NEURAL_SESSIONS
from ssb.suppression.neural.transport import process, record


@ROUTER.get('/api/neural/ws')
def neural_ws(self, u):
    # GET upgrades need the same origin check as POST. Never accept cross-site
    # browser sockets; LAN requests also pass the normal API key check.
    self._check_origin()
    if not self.headers.get('Origin'):
        raise PermissionError('WebSocket requires an origin')
    if self.headers.get('Upgrade', '').lower() != 'websocket':
        raise ValueError('WebSocket upgrade required')
    sid = parse_qs(u.query).get('id', [''])[0]
    with NEURAL_SESSION_LOCK:
        session = NEURAL_SESSIONS.get(sid)
    if session is None:
        raise ValueError('Neural stream is not open')
    maximum = 8 + session['size'] * 4 * 4
    ws = WSConnection(ConnectionType.SERVER)
    ws.initiate_upgrade_connection([(k.encode('ascii'), v.encode('latin-1')) for k,v in self.headers.items()], self.path)
    self.close_connection = True
    self.connection.settimeout(10)
    def send(event):
        self.wfile.write(ws.send(event))
        self.wfile.flush()
    try:
        send(AcceptConnection())
        record(sid, 'ws-open', -1)
        message = bytearray()
        while True:
            data = self.rfile.read1(65536)
            if not data:
                return
            ws.receive_data(data)
            for event in ws.events():
                if isinstance(event, CloseConnection):
                    if event.code != 1006:
                        send(event.response())
                    return
                if isinstance(event, Ping):
                    send(event.response())
                if isinstance(event, TextMessage):
                    send(CloseConnection(code=1003, reason='Binary frames required'));return
                if not isinstance(event, BytesMessage):
                    continue
                message.extend(event.data)
                if len(message)>maximum:
                    send(CloseConnection(code=1009, reason='Neural frame too large'));return
                if not event.message_finished:
                    continue
                seq = -1
                try:
                    if len(message)<8:
                        raise ValueError('Missing neural frame header')
                    seq,count = struct.unpack_from('<II',message)
                    record(sid,'ws-arrival',seq,count=count)
                    received=time.time()*1000
                    reply,cached,lock_ms=process(sid,seq,count,bytes(message[8:]))
                    raw,inference,change,rms=reply
                    peak=getattr(session['model'],'model_peak',None)
                    import math
                    meta=dict(seq=seq,count=count,inference_ms=inference,change=change,rms=rms,
                              model_peak=None if peak is None else round(20*math.log10(max(peak,1e-8)),2),
                              cached=cached,lock_ms=round(lock_ms,3),received_ms=received,ready_ms=time.time()*1000)
                    header=json.dumps(meta,separators=(',',':')).encode('utf-8')
                    record(sid,'ws-write-start',seq,cached=cached)
                    send(BytesMessage(data=struct.pack('<I',len(header))+header+raw))
                    record(sid,'ws-write-end',seq)
                except (OSError,RemoteProtocolError):
                    raise
                except Exception as e:
                    record(sid,'ws-error',seq,error=str(e))
                    send(TextMessage(data=json.dumps({'seq':seq,'error':str(e)})))
                    return
                finally:
                    message.clear()
    except (OSError,RemoteProtocolError):
        # A broken socket can be reopened; the exact last response is cached.
        pass
    finally:
        record(sid,'ws-close',-1)
