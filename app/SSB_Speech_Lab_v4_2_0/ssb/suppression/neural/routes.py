"""Neural engine status, streaming transport and VAD endpoints."""
from __future__ import annotations

import secrets
import time
from threading import Lock
from urllib.parse import parse_qs

import numpy as np

from ssb import config
from ssb.suppression.neural.neural_stream import (PACKET_MS_CHOICES, PACKET_SIZE, StreamBackend,
                                                  installed_models, packet_samples, radio_model_status)
from ssb.suppression.neural.sessions import (NEURAL_SESSION_LOCK, NEURAL_SESSIONS, VAD_SESSION_LOCK,
                                             VAD_SESSIONS, neural_session_close, vad_session_close)
from ssb.suppression.neural.speech_vad import INPUT_SAMPLES, WebRtcVoiceDetector, vad_available
from ssb.suppression.neural.vad_stream import VADStream, GateVADStream, V12_PATH
from ssb.support.router import ROUTER


@ROUTER.get('/api/vad/status')
def vad_status(self, u):
    import sys
    return self._respond_json({'available': vad_available(), 'backend': 'WebRTC GMM / optional CNN-GRU v7 and normalized v12', 'v12_available': V12_PATH.is_file(),
                               'install_command': f'"{sys.executable}" -m pip install webrtcvad-wheels'})


@ROUTER.get('/api/neural/status')
def neural_status(self, u):
    return self._respond_json({'engines': installed_models(),
                               'rnnoise_variants': {'radio': radio_model_status()},
                               'rate': 48000, 'packet_samples': PACKET_SIZE,
                               'block_ms_choices': PACKET_MS_CHOICES})


@ROUTER.post('/api/vad/open')
def vad_open(self, u):
    obj = self._read_json()
    mode = str(obj.get('mode', 'webrtc'))
    if mode not in ('webrtc', 'dual', 'cnn_gru', 'qso', 'v12_gate'):
        raise ValueError('Unknown VAD mode')
    if mode == 'qso':
        from ssb.suppression.neural.qso_analysis import QsoAnalysis
        model = QsoAnalysis()
    elif mode == 'v12_gate':
        model = GateVADStream(obj.get('threshold', .83), obj.get('hold_ms', 1000))
    elif mode == 'cnn_gru':
        model = VADStream()
        model.state.attack_ms = float(np.clip(obj.get('attack_ms', 40), 10, 300))
        model.state.hold_ms = float(np.clip(obj.get('hold_ms', 120), 0, 500))
        model.state.release_ms = float(np.clip(obj.get('release_ms', 300), 20, 1500))
        model.state.threshold = float(np.clip(obj.get('threshold', .5), .01, .99))
    else:
        if not vad_available():
            raise RuntimeError('WebRTC VAD is optional; install webrtcvad-wheels in the app virtual environment')
        model = WebRtcVoiceDetector(aggressiveness=2, dual=(mode == 'dual'))
    sid = secrets.token_urlsafe(24)
    with VAD_SESSION_LOCK:
        if len(VAD_SESSIONS) >= 12:
            raise RuntimeError('Too many VAD sessions')
        VAD_SESSIONS[sid] = {'model': model, 'lock': Lock(), 'seq': 0,
                             'updated': time.monotonic(), 'mode': mode}
    backend = ('CNN-GRU v12 normalized (experimental CF gate protection)' if mode == 'v12_gate' else 'QSO CF70/70 + DPDFNet-2 8 kHz' if mode == 'qso' else 'CNN-GRU v7' if mode == 'cnn_gru'
               else ('Dual WebRTC VAD 8-kHz, mode 2' if mode == 'dual' else 'WebRTC VAD 8-kHz, mode 2'))
    return self._respond_json({'id': sid, 'backend': backend,
                               'packet_samples': INPUT_SAMPLES, 'frame_ms': 20})


@ROUTER.post('/api/vad/close')
def vad_close(self, u):
    obj = self._read_json()
    vad_session_close(str(obj.get('id', '')))
    return self._respond_json({'closed': True})


@ROUTER.post('/api/vad/frame')
def vad_frame(self, u):
    params = parse_qs(u.query)
    sid = params.get('id', [''])[0]
    seq = int(params.get('seq', ['-1'])[0])
    length = int(self.headers.get('Content-Length', '-1'))
    with VAD_SESSION_LOCK:
        session = VAD_SESSIONS.get(sid)
    if session is None:
        raise ValueError('VAD stream is not open')
    expected = INPUT_SAMPLES * (8 if session['mode'] == 'qso' else 4)
    if length != expected:
        raise ValueError('Unexpected VAD packet length')
    data = self.rfile.read(length)
    if len(data) != length:
        raise ValueError('Incomplete VAD packet')
    with session['lock']:
        if seq != session['seq']:
            raise ValueError('VAD packets must be in order')
        result = session['model'].process(np.frombuffer(data, dtype='<f4'))
        if session['mode'] == 'cnn_gru':
            result = {**result, 'speech_fraction': result['speech_state'],
                      'raw_probability': result['probability']}
        session['seq'] += 1
        session['updated'] = time.monotonic()
    return self._respond_json({'seq': seq, **result})


@ROUTER.post('/api/neural/open')
def neural_open(self, u):
    obj = self._read_json()
    engine = str(obj.get('engine', ''))
    # Expensive initialization occurs outside the session table lock.
    packet_ms = obj.get('packet_ms', 20)
    size = packet_samples(packet_ms)
    variant = str(obj.get('model_variant', 'pretrained'))
    if variant == 'pretrained':
        model = StreamBackend(engine, packet_ms=packet_ms)
    else:
        model = StreamBackend(engine, packet_ms=packet_ms, model_variant=variant)
    sid = secrets.token_urlsafe(24)
    with NEURAL_SESSION_LOCK:
        if len(NEURAL_SESSIONS) >= 12:
            model.close()
            raise RuntimeError('Too many live neural sessions; close an earlier preview')
        NEURAL_SESSIONS[sid] = {'model': model, 'lock': Lock(), 'seq': 0,
                                'updated': time.monotonic(), 'size': size,
                                'packet_ms': packet_ms, 'last_reply': None, 'last_input': None,
                                'last_seq': None, 'failed': False}
    return self._respond_json({'id': sid, 'model': model.model_name,
                               'packet_samples': size, 'packet_ms': packet_ms})


@ROUTER.post('/api/neural/close')
def neural_close(self, u):
    obj = self._read_json()
    neural_session_close(str(obj.get('id', '')))
    return self._respond_json({'closed': True})


@ROUTER.post('/api/neural/frame')
def neural_frame(self, u):
    params = parse_qs(u.query)
    sid = params.get('id', [''])[0]
    seq = int(params.get('seq', ['-1'])[0])
    count = int(params.get('count', ['1'])[0])
    length = int(self.headers.get('Content-Length', '-1'))
    with NEURAL_SESSION_LOCK:
        session = NEURAL_SESSIONS.get(sid)
    if session is None:
        self.close_connection = True
        raise ValueError('Neural stream is not open')
    if not 1 <= count <= 4 or length != session['size'] * 4 * count:
        self.close_connection = True
        raise ValueError('Unexpected neural packet length or batch count')
    data = self.rfile.read(length)
    if len(data) != length:
        raise ValueError('Incomplete neural packet')
    with session['lock']:
        if session['failed']:
            raise RuntimeError('Neural session invalid after inference failure; reopen stream')
        if seq == session['last_seq'] and session['last_reply'] is not None:
            if data != session['last_input']:
                raise ValueError('Retry payload differs from previously processed frame')
            reply = session['last_reply']
        elif seq == session['seq']:
            t0 = time.perf_counter()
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
            session['last_reply'] = reply
            session['last_input'] = data
            session['last_seq'] = seq
            session['seq'] += count
        else:
            raise ValueError('Neural packets must be in order')
        session['updated'] = time.monotonic()
    raw, elapsed_ms, model_delta_pct, output_dbfs = reply
    self.send_response(200)
    self.send_header('Content-Type', 'application/octet-stream')
    self.send_header('Content-Length', str(len(raw)))
    self.send_header('X-Inference-Ms', str(round(elapsed_ms, 1)))
    self.send_header('X-Neural-Change-Pct', str(round(model_delta_pct, 2)))
    self.send_header('X-Neural-Output-Rms-Db', str(round(output_dbfs, 2)))
    model_peak = getattr(session['model'], 'model_peak', None)
    if model_peak is not None:
        self.send_header('X-Neural-Model-Peak-Db', str(round(20 * np.log10(max(model_peak, 1e-8)), 2)))
        self.send_header('X-Neural-Startup-Pad-Samples', str(session['model'].startup_padding))
        self.send_header('X-Neural-Overfull-Count', str(session['model'].model_above_one))
    self.send_header('Cache-Control', 'no-store')
    self.end_headers()
    try:
        self.wfile.write(raw)
    except (BrokenPipeError, ConnectionResetError):
        pass


ROUTER.asset('/neural_worklet.js', config.WORKLET_DIR / 'neural_worklet.js')

ROUTER.asset('/neural_transport_worker.js', config.APP_DIR / 'ssb/suppression/neural/neural_transport_worker.js')
ROUTER.asset('/neural_transport_ui.js', config.APP_DIR / 'ssb/suppression/neural/neural_transport_ui.js')
