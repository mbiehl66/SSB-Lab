#!/usr/bin/env python3
"""SSB Speech Lab: localhost-only GUI, offline DSP, USB AF/IF recording."""
from __future__ import annotations
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote
from pathlib import Path
from threading import Thread, Lock
import secrets
from neural_stream import StreamBackend, installed_models, radio_model_status, PACKET_SIZE, packet_samples, PACKET_MS_CHOICES
from datetime import datetime
import webbrowser
import json
import subprocess
import os
import socket
import sys
import traceback
from importlib import metadata
import hashlib
import numpy as np
import shutil
import time
from engine import Settings, run
from recording import Recorder
from if_auto import identify_wav, demodulate_if_48k_to_16k
from speech_vad import WebRtcVoiceDetector, vad_available, INPUT_SAMPLES
from vad_stream import VADStream
import digital

ROOT = Path(__file__).resolve().parent
USER_DATA = Path(os.environ.get('SSB_LAB_DATA_DIR', str(Path.home() / 'Music' / 'SSB Speech Lab')))
UPLOAD_DIR = USER_DATA / 'Imports'
CAPTURE_DIR = Path(os.environ.get('SSB_LAB_CAPTURE_DIR', str(Path.home() / 'Downloads')))
RESULTS_DIR = USER_DATA / 'Processed Audio'
for d in (USER_DATA, UPLOAD_DIR, CAPTURE_DIR, RESULTS_DIR):
    d.mkdir(parents=True, exist_ok=True)

SETTINGS_FILE = USER_DATA / 'settings.json'

def _load_settings():
    try:
        return json.loads(SETTINGS_FILE.read_text())
    except Exception:
        return {}

def _save_settings(patch):
    data = _load_settings()
    data.update(patch)
    try:
        SETTINGS_FILE.write_text(json.dumps(data, indent=2))
    except Exception:
        pass
    return data

class State:
    def __init__(self):
        self.lock = Lock()
        self.if_carrier = float(np.clip(float(_load_settings().get('if_carrier', 12000.0)), 8000, 15500))
        self.rec = Recorder()
        self.selected = None
        self.busy = False
        self.status = 'Ready'
        self.result = None
        self.output_dir = None
        self.error = ''
state = State()
DIGITAL = digital.DigitalSession()
DIGITAL_PTT = digital.PTT()
DIGITAL_TX = digital.Transmitter(DIGITAL_PTT)

# Neural sessions are local-only, short-lived, and use a separate inference
# state per uninterrupted playback. One session never processes concurrent
# packets or packets out of order.
NEURAL_SESSIONS = {}
NEURAL_SESSION_LOCK = Lock()
VAD_SESSIONS = {}
VAD_SESSION_LOCK = Lock()

def vad_session_close(sid):
    with VAD_SESSION_LOCK:
        VAD_SESSIONS.pop(sid, None)


def neural_session_close(sid):
    with NEURAL_SESSION_LOCK:
        session = NEURAL_SESSIONS.pop(sid, None)
    if session is not None:
        with session['lock']:
            session['model'].close()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

class Handler(BaseHTTPRequestHandler):
    # Reuse a single TCP connection for successive 20/30/40 ms packets instead
    # of creating 33-50 Python request threads/connections every second.
    protocol_version='HTTP/1.1'
    server_version='SSBSpeechLab/4.3.03'
    def setup(self):
        super().setup()
        # Avoid delayed-ACK/Nagle stalls on small neural frame responses.
        self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    def log_message(self, fmt, *args):
        # The successful neural stream can produce 50 requests/second.
        # Keep the Terminal readable; preserve HTTP failures for diagnostics.
        if (self.path.startswith('/api/neural/frame') or self.path.startswith('/api/vad/frame')) and len(args)>1 and str(args[1])=='200':
            return
        sys.stderr.write('[SSB] '+fmt%args+'\n')
    def _respond_json(self, data, status=200):
        body=json.dumps(data).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(body)
    def _send_text(self, data: bytes, content_type: str):
        self.send_response(200)
        self.send_header('Content-Type',content_type)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(data)
    def _read_json(self):
        size=int(self.headers.get('Content-Length','0'))
        if size > 1_000_000 or size < 0:
            raise ValueError('Invalid request size')
        raw=self.rfile.read(size) if size else b''
        if not raw:
            return {}
        return json.loads(raw.decode('utf-8'))
    def _read_body(self):
        size=int(self.headers.get('Content-Length','0'))
        if size < 0 or size > 8_000_000:
            raise ValueError('Invalid request size')
        return self.rfile.read(size)
    def _check_origin(self):
        origin=self.headers.get('Origin')
        if origin and origin not in (f'http://127.0.0.1:{self.server.server_port}',
                                     f'http://localhost:{self.server.server_port}'):
            raise PermissionError('This local app rejects cross-site requests')
    def do_GET(self):
        u=urlparse(self.path)
        try:
            if u.path in ('/', '/index.html'):
                return self._send_text((ROOT/'interface.html').read_bytes(),'text/html; charset=utf-8')
            if u.path=='/output_worklet.js':
                return self._send_text((ROOT/'output_worklet.js').read_bytes(), 'application/javascript; charset=utf-8')
            if u.path=='/neural_worklet.js':
                return self._send_text((ROOT/'neural_worklet.js').read_bytes(), 'application/javascript; charset=utf-8')
            if u.path=='/solar_comb.js':
                return self._send_text((ROOT/'solar_comb.js').read_bytes(), 'application/javascript; charset=utf-8')
            if u.path=='/live_worklet.js':
                return self._send_text((ROOT/'live_worklet.js').read_bytes(), 'application/javascript; charset=utf-8')
            if u.path=='/front_end_worklet.js':
                return self._send_text((ROOT/'front_end_worklet.js').read_bytes(), 'application/javascript; charset=utf-8')
            if u.path=='/if_demod_worklet.js':
                return self._send_text((ROOT/'if_demod_worklet.js').read_bytes(), 'application/javascript; charset=utf-8')
            if u.path=='/digital_ui.js':
                return self._send_text((ROOT/'digital_ui.js').read_bytes(), 'application/javascript; charset=utf-8')
            if u.path=='/api/spectrum':
                from scipy import signal as scipy_signal
                import soundfile as sf
                with state.lock:
                    path = state.selected
                if path is None or not path.is_file():
                    raise FileNotFoundError('Load a recording first')
                with sf.SoundFile(str(path)) as sfh:
                    fs = sfh.samplerate
                    # Compute spectra of spaced windows throughout the recording,
                    # rather than loading the full hour-long file into memory.
                    n = min(12, max(1, int(len(sfh) // (fs*5))))
                    segments=[]
                    for pos in np.linspace(0, max(0,len(sfh)-fs*2),n).astype(int):
                        sfh.seek(int(pos))
                        a=sfh.read(frames=min(fs*2,len(sfh)-int(pos)),dtype='float32',always_2d=True).mean(axis=1)
                        if a.size >= 1024:segments.append(a)
                if not segments: raise ValueError('Recording too short for spectrum')
                powers=[]
                for a in segments:
                    freq, v=scipy_signal.welch(a,fs=fs,nperseg=min(4096,len(a)))
                    powers.append(np.interp(np.linspace(0,4000,401),freq,v,left=v[0],right=0))
                # Convert Welch's one-sided Hann PSD (power/Hz) to the
                # sinusoidal amplitude represented by each FFT bin. A
                # 0.1-full-scale sine at a bin centre is about -20 dBFS,
                # making the fixed chart scale meaningful for recorded audio.
                fft_n=min(4096,min(map(len,segments)))
                db=10*np.log10(np.maximum(np.mean(powers,axis=0)*3.0*fs/fft_n,1e-15))
                return self._respond_json({'freq_hz':list(range(0,4001,10)),
                    'db':np.round(db,1).tolist(), 'kind':'averaged input amplitude (approximate dBFS)'})
            if u.path=='/api/source':
                with state.lock:
                    path=state.selected
                if path is None or not path.is_file():
                    raise FileNotFoundError('Load a recording first')
                return self._send_audio(path)
            if u.path=='/api/vad/status':
                return self._respond_json({'available':vad_available(), 'backend':'WebRTC GMM / optional CNN-GRU v7',
                    'install_command':f'\"{sys.executable}\" -m pip install webrtcvad-wheels'})
            if u.path=='/api/neural/status':
                return self._respond_json({'engines': installed_models(), 'rnnoise_variants':{'radio': radio_model_status()}, 'rate':48000, 'packet_samples':PACKET_SIZE, 'block_ms_choices':PACKET_MS_CHOICES})
            if u.path=='/api/capabilities':
                engines=installed_models()
                return self._respond_json({'engines':engines,
                  'neural_ready':any(v['installed'] for v in engines.values()),
                  'neural_mode':'live_streaming', 'python':sys.executable})
            if u.path=='/api/version':
                names=('app.py','engine.py','interface.html','digital_ui.js','live_worklet.js','front_end_worklet.js','dsp.py','broadband_chain.py','speech_alc.py','level_restore.py','suppression_levels.py','neural_stream.py','neural_worklet.js','output_worklet.js','solar_comb.js','if_demod_worklet.js','if_auto.py','speech_vad.py')
                hashes={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()[:12]
                        for name in names if (ROOT/name).is_file()}
                return self._respond_json({'version':'4.3.03','app_directory':str(ROOT),
                                           'python':sys.executable,'asset_hashes':hashes})
            if u.path=='/api/selftest':
                # Test the offline noise suppression mathematically, without
                # using a radio recording or producing an audible effect.
                from dsp import stft_process, PROC_FS
                rng=np.random.default_rng(2026)
                x=rng.normal(0,0.10,PROC_FS*2).astype(np.float32)
                y, details=stft_process(x,PROC_FS,0.0,1.0,2048,14.0,8.0,0)
                rx=float(np.sqrt(np.mean(x.astype(np.float64)**2)))
                ry=float(np.sqrt(np.mean(y.astype(np.float64)**2)))
                attenuation_db=float(20*np.log10(max(rx,1e-12)/max(ry,1e-12)))
                return self._respond_json({'test':'2 s synthetic broadband noise',
                    'noise_reduction':100,'attenuation_db':round(attenuation_db,2),
                    'pass':attenuation_db>1.0,
                    'interpretation':'Algorithm changes synthetic noise; this does NOT establish SSB intelligibility improvement.'})
            if u.path=='/api/status':
                with state.lock:
                    data={'selected':str(state.selected) if state.selected else '',
                          'busy':state.busy,'status':state.status,'error':state.error,
                          'result':state.result}
                data['recording']=state.rec.status()
                data['data_dir']=str(USER_DATA)
                return self._respond_json(data)
            if u.path=='/api/rig/set':
                obj=self._read_json()
                hz=float(obj.get('hz',0))
                if not (100_000 <= hz <= 150_000_000):
                    raise ValueError('Frequency out of range')
                if not DIGITAL_PTT.set_vfo(hz):
                    raise RuntimeError('flrig did not accept the frequency: '+DIGITAL_PTT.last_error)
                return self._respond_json({'hz':hz})
            if u.path=='/api/client-error':
                obj=self._read_json()
                print('[CLIENT ERROR]', json.dumps(obj)[:1200], flush=True)
                return self._respond_json({'logged':True})
            if u.path=='/api/rig':
                st=DIGITAL_PTT.status()
                return self._respond_json({'available':bool(st.get('available')),'hz':st.get('vfo_hz')})
            if u.path=='/api/rig/set':
                obj=self._read_json()
                hz=float(obj.get('hz',0))
                if not (100_000 <= hz <= 150_000_000):
                    raise ValueError('Frequency out of range')
                if not DIGITAL_PTT.set_vfo(hz):
                    raise RuntimeError('flrig did not accept the frequency: '+DIGITAL_PTT.last_error)
                return self._respond_json({'hz':hz})
            if u.path=='/api/if/carrier':
                if self.command=='POST':
                    obj=self._read_json()
                    hz=float(obj.get('hz',12000))
                    if not (8000<=hz<=15500):
                        raise ValueError('IF carrier must be between 8000 and 15500 Hz')
                    with state.lock:
                        state.if_carrier=hz
                    _save_settings({'if_carrier':hz})
                return self._respond_json({'hz':state.if_carrier})
            if u.path=='/api/devices':
                force='refresh=1' in (u.query or '')
                return self._respond_json({'devices':state.rec.devices(force)})
            if u.path=='/api/audio':
                name=parse_qs(u.query).get('file',[''])[0]
                with state.lock:
                    if state.result is None or name not in [x['file'] for x in state.result.get('tracks',[])]:
                        raise FileNotFoundError('Track is unavailable')
                    p=state.output_dir/name
                return self._send_audio(p)
            if u.path=='/api/digital/tx/devices':
                return self._respond_json({'devices':digital.transmit_output_devices()})
            if u.path=='/api/digital/status':
                return self._respond_json({'tools':digital.tools(),'fldigi':digital.FLDIGI.status(),'if_carrier':state.if_carrier,
                    'ptt':DIGITAL_PTT.status(),'tx':DIGITAL_TX.status(),
                    'session':{'status':DIGITAL.status,'mode':DIGITAL.mode,'device':DIGITAL.device,'error':DIGITAL.error,'wpm':DIGITAL.wpm},
                    'modes':[{'id':m,'label':digital.MODE_LABELS[m],'decoder':digital.decoder_for(m)} for m in digital.DIGITAL_MODES]})
            if u.path=='/api/digital/text':
                since=int(parse_qs(u.query).get('since',['0'])[0] or 0)
                return self._respond_json({'entries':DIGITAL.text_since(since),'seq':DIGITAL.seq})
            self.send_error(404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # Client stopped audio playback before response headers/body completed.
            return
        except Exception as e:
            self._respond_json({'error':str(e)}, 400)
    def _send_audio(self,p):
        length=p.stat().st_size
        rng=self.headers.get('Range')
        start,end=0,length-1
        if rng:
            if not rng.startswith('bytes=') or ',' in rng:
                self.send_error(416);return
            spec=rng[6:]
            a,b=spec.split('-',1)
            if not a:
                n=int(b);start=max(0,length-n)
            else:
                start=int(a)
                if b:end=min(length-1,int(b))
            if start>=length or end<start:
                self.send_error(416);return
        size=end-start+1
        self.send_response(206 if rng else 200)
        self.send_header('Content-Type','audio/wav')
        self.send_header('Accept-Ranges','bytes')
        if rng: self.send_header('Content-Range',f'bytes {start}-{end}/{length}')
        self.send_header('Content-Length',str(size))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        with p.open('rb') as f:
            f.seek(start)
            while size:
                buf=f.read(min(size,64*1024))
                if not buf:break
                try:
                    self.wfile.write(buf)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    # Browsers abort range transfers when the listener changes tracks.
                    return
                size-=len(buf)
    def do_POST(self):
        try:
            self._check_origin()
            u=urlparse(self.path)
            if u.path=='/api/client-error':
                obj=self._read_json()
                print('[CLIENT ERROR]', json.dumps(obj)[:1200], flush=True)
                return self._respond_json({'logged':True})
            if u.path=='/api/if/carrier':
                obj=self._read_json()
                hz=float(obj.get('hz',12000))
                if not (8000<=hz<=15500):
                    raise ValueError('IF carrier must be between 8000 and 15500 Hz')
                with state.lock:
                    state.if_carrier=hz
                _save_settings({'if_carrier':hz})
                return self._respond_json({'hz':hz})
            if u.path=='/api/rig/set':
                obj=self._read_json()
                hz=float(obj.get('hz',0))
                if not (100_000 <= hz <= 150_000_000):
                    raise ValueError('Frequency out of range')
                if not DIGITAL_PTT.set_vfo(hz):
                    raise RuntimeError('flrig did not accept the frequency: '+DIGITAL_PTT.last_error)
                return self._respond_json({'hz':hz})
            if u.path=='/api/vad/open':
                obj=self._read_json()
                mode=str(obj.get('mode','webrtc'))
                if mode not in ('webrtc','dual','cnn_gru'):raise ValueError('Unknown VAD mode')
                if mode=='cnn_gru':
                    model=VADStream()
                    model.state.attack_ms=float(np.clip(obj.get('attack_ms',40),10,300))
                    model.state.hold_ms=float(np.clip(obj.get('hold_ms',120),0,500))
                    model.state.release_ms=float(np.clip(obj.get('release_ms',300),20,1500))
                    model.state.threshold=float(np.clip(obj.get('threshold',.5),.01,.99))
                else:
                    if not vad_available():
                        raise RuntimeError('WebRTC VAD is optional; install webrtcvad-wheels in the app virtual environment')
                    model = WebRtcVoiceDetector(aggressiveness=2,dual=(mode=='dual'))
                sid = secrets.token_urlsafe(24)
                with VAD_SESSION_LOCK:
                    if len(VAD_SESSIONS) >= 12: raise RuntimeError('Too many VAD sessions')
                    VAD_SESSIONS[sid] = {'model':model,'lock':Lock(),'seq':0,'updated':time.monotonic(),'mode':mode}
                return self._respond_json({'id':sid,'backend':('CNN-GRU v7' if mode=='cnn_gru' else ('Dual WebRTC VAD 8-kHz, mode 2' if mode=='dual' else 'WebRTC VAD 8-kHz, mode 2')),
                                           'packet_samples':INPUT_SAMPLES,'frame_ms':20})
            if u.path=='/api/vad/close':
                obj=self._read_json()
                vad_session_close(str(obj.get('id','')))
                return self._respond_json({'closed':True})
            if u.path=='/api/vad/frame':
                params=parse_qs(u.query)
                sid=params.get('id',[''])[0]
                seq=int(params.get('seq',['-1'])[0])
                length=int(self.headers.get('Content-Length','-1'))
                with VAD_SESSION_LOCK: session=VAD_SESSIONS.get(sid)
                if session is None: raise ValueError('VAD stream is not open')
                if length != INPUT_SAMPLES*4: raise ValueError('Unexpected VAD packet length')
                data=self.rfile.read(length)
                if len(data)!=length: raise ValueError('Incomplete VAD packet')
                with session['lock']:
                    if seq != session['seq']: raise ValueError('VAD packets must be in order')
                    result=session['model'].process(np.frombuffer(data,dtype='<f4'))
                    if session['mode']=='cnn_gru':
                        result={**result,'speech_fraction':result['speech_state'],'raw_probability':result['probability']}
                    session['seq']+=1
                    session['updated']=time.monotonic()
                return self._respond_json({'seq':seq,**result})
            if u.path=='/api/neural/open':
                obj = self._read_json()
                engine = str(obj.get('engine', ''))
                # Expensive initialization occurs outside session table lock.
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
                    NEURAL_SESSIONS[sid] = {'model': model, 'lock': Lock(),
                                            'seq': 0, 'updated': time.monotonic(), 'size': size, 'packet_ms': packet_ms, 'last_reply': None, 'last_input': None}
                return self._respond_json({'id': sid, 'model': model.model_name, 'packet_samples':size, 'packet_ms':packet_ms})
            if u.path=='/api/neural/close':
                obj = self._read_json()
                neural_session_close(str(obj.get('id', '')))
                return self._respond_json({'closed':True})
            if u.path=='/api/neural/frame':
                params = parse_qs(u.query)
                sid = params.get('id',[''])[0]
                seq = int(params.get('seq',['-1'])[0])
                length = int(self.headers.get('Content-Length', '-1'))
                with NEURAL_SESSION_LOCK:
                    session = NEURAL_SESSIONS.get(sid)
                if session is None:
                    raise ValueError('Neural stream is not open')
                if length != session['size'] * 4:
                    raise ValueError('Unexpected neural packet length')
                data = self.rfile.read(length)
                if len(data) != length:
                    raise ValueError('Incomplete neural packet')
                with session['lock']:
                    if seq == session['seq'] - 1 and session['last_reply'] is not None:
                        # Response lost: replay only the identical last packet,
                        # without advancing a stateful neural model twice.
                        if data != session['last_input']:
                            raise ValueError('Retry payload differs from previously processed frame')
                        reply = session['last_reply']
                    elif seq == session['seq']:
                        t0 = time.perf_counter()
                        result = session['model'].process(np.frombuffer(data,dtype='<f4'))
                        elapsed_ms = (time.perf_counter() - t0) * 1000
                        raw = result.astype('<f4',copy=False).tobytes()
                        original = np.frombuffer(data, dtype='<f4')
                        input_power = float(np.mean(np.square(original, dtype=np.float64)))
                        output_power = float(np.mean(np.square(result, dtype=np.float64)))
                        delta_power = float(np.mean(np.square(result-original, dtype=np.float64)))
                        model_delta_pct = min(9999., 100.*np.sqrt(delta_power/max(input_power, 1.e-12)))
                        output_dbfs = 10*np.log10(max(output_power,1.e-14))
                        reply = (raw, round(elapsed_ms,1), round(model_delta_pct,2), round(output_dbfs,2))
                        session['last_reply'] = reply
                        session['last_input'] = data
                        session['seq'] += 1
                    else:
                        raise ValueError('Neural packets must be in order')
                    session['updated'] = time.monotonic()
                raw, elapsed_ms, model_delta_pct, output_dbfs = reply
                self.send_response(200)
                self.send_header('Content-Type', 'application/octet-stream')
                self.send_header('Content-Length',str(len(raw)))
                self.send_header('X-Inference-Ms',str(round(elapsed_ms,1)))
                self.send_header('X-Neural-Change-Pct',str(round(model_delta_pct,2)))
                self.send_header('X-Neural-Output-Rms-Db',str(round(output_dbfs,2)))
                model_peak=getattr(session['model'],'model_peak',None)
                if model_peak is not None:
                    self.send_header('X-Neural-Model-Peak-Db',str(round(20*np.log10(max(model_peak,1e-8)),2)))
                    self.send_header('X-Neural-Startup-Pad-Samples',str(session['model'].startup_padding))
                    self.send_header('X-Neural-Overfull-Count',str(session['model'].model_above_one))
                self.send_header('Cache-Control','no-store')
                self.end_headers()
                try: self.wfile.write(raw)
                except (BrokenPipeError,ConnectionResetError): pass
                return
            if u.path=='/api/upload':
                with state.lock:
                    if state.busy or state.rec.status()['active']:
                        raise RuntimeError('Stop the current job before selecting another recording')
                name=unquote(parse_qs(u.query).get('name',['recording.wav'])[0])
                name=Path(name.replace('\\','/')).name
                # Accept common compressed formats; decode with FFmpeg to a stable
                # 16 kHz, 16-bit mono WAV for the signal-processing engine.
                allowed=('.wav','.flac','.ogg','.aiff','.aif','.mp3',
                         '.m4a','.aac','.opus','.wma','.mp4','.m4v')
                if not name.lower().endswith(allowed):
                    raise ValueError('Unsupported file type. Choose MP3, WAV, FLAC, OGG, AIFF, M4A, MP4, AAC, Opus or WMA.')
                length=int(self.headers.get('Content-Length','0'))
                if not 0 < length <= 350_000_000:
                    raise ValueError('File must be smaller than 350 MB.')
                stamp=datetime.now().strftime('%Y%m%d_%H%M%S_%f_')
                raw_path=UPLOAD_DIR/(stamp+name)
                converted=UPLOAD_DIR/(stamp+Path(name).stem+'.wav')
                if converted==raw_path:
                    converted=UPLOAD_DIR/(stamp+Path(name).stem+'_decoded.wav')
                try:
                    with raw_path.open('wb') as f:
                        remain=length
                        while remain:
                            buf=self.rfile.read(min(remain,1024*1024))
                            if not buf:raise IOError('Incomplete file upload')
                            f.write(buf)
                            remain-=len(buf)
                    exe=shutil.which('ffmpeg')
                    if not exe:
                        raise RuntimeError('FFmpeg is missing. Install it with: brew install ffmpeg')
                    # Preserve IF above 8 kHz by decoding to 48 kHz FIRST.
                    # Using the first channel avoids phase cancellation if a
                    # stereo audio capture duplicated/delayed the IF on ch 2.
                    temp48=UPLOAD_DIR/(stamp+Path(name).stem+'_48k_unclassified.wav')
                    try:
                        cmd=[exe,'-nostdin','-hide_banner','-loglevel','error','-y',
                             '-i',str(raw_path),'-map','0:a:0','-vn',
                             '-af','pan=mono|c0=c0', '-ar','48000',
                             '-c:a','pcm_s24le',str(temp48)]
                        completed=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                                 timeout=180,check=False)
                        if completed.returncode!=0:
                            detail=completed.stderr.decode('utf-8',errors='replace').strip()
                            raise ValueError('Cannot decode this audio file: '+(detail[-360:] or 'FFmpeg failed'))
                        detection=identify_wav(temp48)
                        if detection['mode']=='if':
                            demodulate_if_48k_to_16k(temp48,converted,state.if_carrier)
                        else:
                            # Audio files must be 16 kHz for the offline DSP.
                            cmd=[exe,'-nostdin','-hide_banner','-loglevel','error','-y',
                                 '-i',str(temp48),'-ar','16000','-c:a','pcm_s16le',str(converted)]
                            completed=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                                     timeout=180,check=False)
                            if completed.returncode!=0:
                                raise ValueError('Cannot resample AF recording')
                    finally:
                        temp48.unlink(missing_ok=True)
                    import soundfile as sf
                    info=sf.info(str(converted))
                    if info.channels!=1 or info.frames<8000:
                        raise ValueError('Audio file too short or invalid (minimum 0.5 seconds).')
                    if info.duration>3600:
                        raise ValueError('Recording is too long (limit 60 minutes).')
                except Exception:
                    converted.unlink(missing_ok=True)
                    raw_path.unlink(missing_ok=True)
                    raise
                with state.lock:
                    state.selected=converted
                    state.result=None
                    state.error=''
                return self._respond_json({'selected':str(converted),
                                           'source_name':name,'duration':round(info.duration,1),
                                           'converted':name.lower().endswith(('.mp3','.m4a','.aac','.opus','.wma')),
                                           'input_type':detection['mode'].upper(),
                                           'input_uncertain':detection['uncertain'],
                                           'input_band_ratio_db':detection['confidence_db']})
            if u.path=='/api/record/start':
                o=self._read_json()
                with state.lock:
                    if state.busy:raise RuntimeError('Wait until processing completes')
                dev=o.get('device')
                if dev in (None,''):
                    raise ValueError('No capture device selected. Scan devices and choose the radio input.')
                device=int(dev)
                filepath=CAPTURE_DIR/(datetime.now().strftime('LiveAudio_%Y-%m-%d_%H-%M-%S')+'.wav')
                path=state.rec.start(device,filepath)
                return self._respond_json({'file':path})
            if u.path=='/api/record/stop':
                result=state.rec.stop()
                raw_path=Path(result['file'])
                # Retain the original capture on disk for reproducibility;
                # feed the converted AF variant to the DSP/file preview.
                from scipy import signal as scipy_signal
                import soundfile as sf
                info=sf.info(str(raw_path))
                if info.samplerate != 48000:
                    raise ValueError('Recording rate must be 48 kHz for automatic IF detection; original capture preserved')
                detection=identify_wav(raw_path)
                converted=raw_path.with_name(raw_path.stem+'_AF.wav')
                if detection['mode']=='if':
                    demodulate_if_48k_to_16k(raw_path,converted,state.if_carrier)
                else:
                    exe=shutil.which('ffmpeg')
                    if not exe:raise RuntimeError('Install ffmpeg for AF recording conversion')
                    completed=subprocess.run([exe,'-nostdin','-v','error','-y',
                               '-i',str(raw_path),'-ar','16000','-ac','1','-c:a','pcm_s16le',str(converted)],
                               stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180,check=False)
                    if completed.returncode:raise ValueError('AF recording resampling failed')
                with state.lock:
                    state.selected=converted
                    state.result=None
                    state.error=''
                result.update({'file':str(converted),'raw_file':str(raw_path),
                               'input_type':detection['mode'].upper(),
                               'input_uncertain':detection['uncertain']})
                return self._respond_json(result)
            if u.path=='/api/process':
                o=self._read_json()
                cfg=Settings.from_json(o)
                with state.lock:
                    if state.busy:raise RuntimeError('Already processing')
                    if state.rec.status()['active']:raise RuntimeError('Stop recording before processing')
                    if not state.selected or not state.selected.exists():
                        raise ValueError('Load a WAV or record audio before processing')
                    src=state.selected
                    out=RESULTS_DIR/datetime.now().strftime('%Y-%m-%d_%H-%M-%S_%f')
                    state.busy=True
                    state.status='Starting DSP'
                    state.result=None
                    state.output_dir=out
                    state.error=''
                def worker():
                    try:
                        def progress(msg):
                            with state.lock:state.status=msg
                        result=run(src,out,cfg,progress)
                        result['run_id'] = out.name
                        with state.lock:
                            state.result=result
                            state.status='Finished'
                    except Exception as e:
                        traceback.print_exc()
                        with state.lock:
                            state.error=str(e)
                            state.status='Processing failed'
                    finally:
                        with state.lock:state.busy=False
                Thread(target=worker,daemon=True).start()
                return self._respond_json({'started':True})
            if u.path=='/api/digital/tune':
                obj=self._read_json()
                fname=str(obj.get('file') or '')
                src=Path(fname) if fname else None
                if src is not None and not src.exists():
                    with state.lock:
                        src=state.selected if state.selected and state.selected.exists() else None
                best=digital.find_cw_note(obj.get('device'), float(obj.get('seconds',3)),
                                           file_path=src if src is not None else None,
                                           lo=obj.get('lo'), hi=obj.get('hi'))
                if not best:
                    raise ValueError('No keyed CW note found')
                return self._respond_json(best)
            if u.path=='/api/digital/wpm':
                obj=self._read_json()
                DIGITAL.set_wpm(obj.get('wpm'))
                return self._respond_json({'ok':True})
            if u.path=='/api/digital/start':
                obj=self._read_json()
                if obj.get('stream'):
                    DIGITAL.start_stream(str(obj.get('mode','cw_builtin')),
                                         float(obj.get('tone_hz',700)), float(obj.get('wpm',15)),
                                         reverse=bool(obj.get('reverse',False)))
                    return self._respond_json({'started':True,'stream':True,'mode':DIGITAL.mode,'decoder':digital.decoder_for(DIGITAL.mode)})
                fname=str(obj.get('file') or '')
                if fname:
                    with state.lock:
                        src=state.selected if state.selected and state.selected.exists() else None
                    if src is None:
                        cand=Path(fname)
                        src=cand if cand.exists() else None
                    if src is None:
                        raise ValueError('Load a file before decoding it')
                    DIGITAL.start_file(src, str(obj.get('mode','cw_builtin')),
                                       float(obj.get('tone_hz',700)), float(obj.get('wpm',15)),
                                       obj.get('lo'), obj.get('hi'), reverse=bool(obj.get('reverse',False)))
                    return self._respond_json({'started':True,'mode':DIGITAL.mode,'file':str(src),'decoder':digital.decoder_for(DIGITAL.mode)})
                DIGITAL.start(obj.get('device'), str(obj.get('mode','cw')),
                              float(obj.get('tone_hz',700)), float(obj.get('wpm',15)),
                              reverse=bool(obj.get('reverse',False)))
                return self._respond_json({'started':True,'mode':DIGITAL.mode,'decoder':digital.decoder_for(DIGITAL.mode)})
            if u.path=='/api/digital/stop':
                self._read_json()
                DIGITAL.stop(); return self._respond_json({'stopped':True})
            if u.path=='/api/digital/install':
                obj=self._read_json()
                tool=str(obj.get('tool',''))
                if tool!='js8call':
                    raise ValueError('Unknown tool')
                return self._respond_json(digital.install_js8call())
            if u.path=='/api/digital/launch':
                obj=self._read_json()
                return self._respond_json(digital.launch_tool(str(obj.get('tool',''))))
            if u.path=='/api/digital/feed':
                raw=self._read_body()
                DIGITAL.feed(np.frombuffer(raw, dtype='<f4').copy())
                return self._respond_json({'fed':len(raw)//4})
            if u.path=='/api/digital/tx':
                obj=self._read_json()
                DIGITAL_TX.send(str(obj.get('text','')), str(obj.get('mode','cw')),
                                float(obj.get('wpm',20)), float(obj.get('tone_hz',700)),
                                obj.get('device'), bool(obj.get('ptt',True)))
                return self._respond_json({'sending':True})
            if u.path=='/api/digital/tx/stop':
                DIGITAL_TX.stop(); return self._respond_json({'stopped':True})
            if u.path=='/api/digital/ptt':
                obj=self._read_json(); ok=DIGITAL_PTT.key(bool(obj.get('on')))
                return self._respond_json({'ok':ok,'ptt':DIGITAL_PTT.status()})
            if u.path=='/api/digital/log':
                obj=self._read_json()
                pkt=digital.log_rumlog(str(obj.get('call','')), float(obj.get('freq',0)),
                    str(obj.get('mode','CW')), host=str(obj.get('host','127.0.0.1')),
                    port=int(obj.get('port',2237)), rst_sent=str(obj.get('rst_sent','599')),
                    rst_rcvd=str(obj.get('rst_rcvd','599')), my_call=str(obj.get('my_call','')),
                    my_grid=str(obj.get('my_grid','')))
                return self._respond_json({'sent':True,'packet':pkt})
            if u.path=='/api/quit':
                with NEURAL_SESSION_LOCK: ids = list(NEURAL_SESSIONS)
                for sid in ids: neural_session_close(sid)
                with VAD_SESSION_LOCK: vad_ids=list(VAD_SESSIONS)
                for sid in vad_ids: vad_session_close(sid)
                if state.rec.status()['active']:
                    state.rec.stop()
                self._respond_json({'stopped':True})
                Thread(target=self.server.shutdown,daemon=True).start()
                return
            self.send_error(404)
        except Exception as e:
            self._respond_json({'error':str(e)}, 400)

def main():
    port=int(os.environ.get('SSB_LAB_PORT','50029'))
    try:
        server=Server(('127.0.0.1',port),Handler)
    except OSError:
        server=Server(('127.0.0.1',0),Handler)
    url=f'http://127.0.0.1:{server.server_port}/'
    print('SSB Speech Lab available at',url,flush=True)
    if not os.environ.get('SSB_LAB_NO_BROWSER'):
        def launch_browser():
            time.sleep(0.6)
            if sys.platform == 'darwin':
                try:
                    subprocess.Popen(['/usr/bin/open', url],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return
                except OSError:
                    pass
            webbrowser.open(url)
        Thread(target=launch_browser, daemon=True).start()
    Thread(target=state.rec.devices, daemon=True).start()
    try:
        server.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    finally:
        if state.rec.status()['active']:
            state.rec.stop()
        server.server_close()

if __name__=='__main__':
    main()
