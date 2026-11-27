"""Shared ordered inference, exactly-once retry cache, and bounded server trace."""
from __future__ import annotations
from collections import OrderedDict, deque
from threading import Lock
import time
import numpy as np
from ssb.suppression.neural.sessions import NEURAL_SESSION_LOCK, NEURAL_SESSIONS

_TRACES = OrderedDict()
_TRACE_LOCK = Lock()

def record(sid, event, seq, **fields):
    with _TRACE_LOCK:
        rows = _TRACES.setdefault(sid, deque(maxlen=2048))
        rows.append(dict(t_ms=round(time.time()*1000, 3), event=event, seq=seq, **fields))
        _TRACES.move_to_end(sid)
        while len(_TRACES) > 24:
            _TRACES.popitem(last=False)

def server_trace(sid):
    with _TRACE_LOCK:
        return list(_TRACES.get(sid, ()))

def process(sid, seq, count, data):
    with NEURAL_SESSION_LOCK:
        session = NEURAL_SESSIONS.get(sid)
    if session is None:
        raise ValueError('Neural stream is not open')
    if seq < 0 or not 1 <= count <= 4 or len(data) != session['size'] * 4 * count:
        raise ValueError('Unexpected neural packet length or batch count')
    lock_start = time.perf_counter()
    with session['lock']:
        lock_ms = (time.perf_counter() - lock_start) * 1000
        record(sid, 'lock', seq, lock_ms=round(lock_ms, 3))
        if session.get('closed'):
            raise ValueError('Neural session closed')
        cached = False
        if session['failed']:
            raise RuntimeError('Neural session invalid after inference failure; reopen stream')
        if seq == session['last_seq'] and session['last_reply'] is not None:
            if data != session['last_input']:
                raise ValueError('Retry payload differs from previously processed frame')
            reply = session['last_reply']
            cached = True
        elif seq == session['seq']:
            t0 = time.perf_counter()
            record(sid, 'inference-start', seq, count=count)
            original = np.frombuffer(data, dtype='<f4')
            try:
                result = np.concatenate([
                    session['model'].process(original[i:i+session['size']])
                    for i in range(0, original.size, session['size'])
                ])
            except Exception as exc:
                session['failed'] = True
                raise RuntimeError(f'Neural inference at sequence {seq}: {exc}') from exc
            elapsed_ms = (time.perf_counter() - t0) * 1000 / count
            raw = result.astype('<f4', copy=False).tobytes()
            input_power = float(np.mean(np.square(original, dtype=np.float64)))
            output_power = float(np.mean(np.square(result, dtype=np.float64)))
            delta_power = float(np.mean(np.square(result - original, dtype=np.float64)))
            model_delta_pct = min(9999., 100. * np.sqrt(delta_power / max(input_power, 1.e-12)))
            output_dbfs = 10 * np.log10(max(output_power, 1.e-14))
            reply = (raw, round(elapsed_ms, 1), round(model_delta_pct, 2), round(output_dbfs, 2))
            record(sid, 'inference-end', seq, inference_ms=reply[1])
            session['last_reply'] = reply
            session['last_input'] = data
            session['last_seq'] = seq
            session['seq'] += count
        else:
            raise ValueError('Neural packets must be in order')
        session['updated'] = time.monotonic()
    return reply, cached, lock_ms
