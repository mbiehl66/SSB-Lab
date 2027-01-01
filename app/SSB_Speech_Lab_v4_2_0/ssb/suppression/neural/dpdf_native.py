"""Native-rate DPDFNet streaming inference, adapted from DPDFNet 0.6.0.

Upstream: https://github.com/ceva-ip/DPDFNet (Daniel Rika, Apache-2.0).
See DPDFNET_LICENSE at the application root. Changes: explicit local model
paths, native-rate-only processing, no downloads or offline librosa API.
The original Vorbis window, metadata initialization, CPU session options,
FFT, recurrent state, and overlap-add arithmetic are retained.
"""
from __future__ import annotations
import os
import sys
from pathlib import Path
from threading import Lock
import numpy as np

VERSION = '0.6.0 (vendored native stream)'


def local_model_path(filename, explicit=None):
    """Match upstream local cache resolution; never download or write caches."""
    if explicit is not None:
        path = Path(explicit).expanduser()
    elif os.environ.get('DPDFNET_MODEL_DIR'):
        path = Path(os.environ['DPDFNET_MODEL_DIR']).expanduser() / filename
    else:
        override = os.environ.get('DPDFNET_CACHE_DIR')
        if override:
            cache = Path(override).expanduser()
        elif os.name == 'nt':
            cache = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData/Local') / 'dpdfnet'
        elif sys.platform == 'darwin':
            cache = Path.home() / 'Library/Caches/dpdfnet'
        else:
            cache = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / 'dpdfnet'
        path = cache / 'models' / filename
    path = path.resolve()
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError(f'Local DPDFNet model missing or empty: {path}')
    return path


_SESSIONS = {}
_SESSIONS_LOCK = Lock()


def shared_session(path):
    """Load each graph once; the recurrent state lives in NativeStream.

    ONNX Runtime 1.16.3, the version for macOS 10.15, holds the Python
    interpreter while it loads a graph. Loading during reception froze the
    whole server and ended a DPDF stream that was already playing.
    """
    import onnxruntime as ort
    stat = path.stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    with _SESSIONS_LOCK:
        if key not in _SESSIONS:
            options = ort.SessionOptions()
            options.intra_op_num_threads = 1
            options.inter_op_num_threads = 1
            options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            _SESSIONS[key] = ort.InferenceSession(str(path), sess_options=options,
                                                  providers=['CPUExecutionProvider'])
        return _SESSIONS[key]


def preload_listening_models():
    """Load both models before reception starts. Errors surface on selection."""
    from .neural_stream import DPDF_MODEL_DIR, DPDF_MODEL_FILES
    for filename, _ in DPDF_MODEL_FILES.values():
        try:
            shared_session(local_model_path('', DPDF_MODEL_DIR / filename))
        except Exception as exc:
            print('DPDF model not preloaded:', filename, exc, file=sys.stderr, flush=True)


class NativeStream:
    def __init__(self, onnx_path, sample_rate):
        os.environ['ORT_DISABLE_TELEMETRY'] = '1'
        self.session = shared_session(local_model_path('', onnx_path))
        if 'CPUExecutionProvider' not in self.session.get_providers():
            raise RuntimeError('DPDFNet requires ONNX CPUExecutionProvider')
        inputs, outputs = self.session.get_inputs(), self.session.get_outputs()
        if len(inputs) < 2 or len(outputs) < 2:
            raise ValueError('Expected streaming graph with spectrum and recurrent state')
        self._in_spec, self._in_state = inputs[0].name, inputs[1].name
        self._out_spec, self._out_state = outputs[0].name, outputs[1].name
        meta = self.session.get_modelmeta().custom_metadata_map
        state_size = int(meta['state_size'])
        erb_size, spec_size = int(meta['erb_norm_state_size']), int(meta['spec_norm_state_size'])
        self._initial_state = np.zeros(state_size, dtype=np.float32)
        self._initial_state[:erb_size] = np.array([float(x) for x in meta['erb_norm_init'].split(',')], dtype=np.float32)
        self._initial_state[erb_size:erb_size+spec_size] = np.array([float(x) for x in meta['spec_norm_init'].split(',')], dtype=np.float32)
        self._model_sr = int(sample_rate)
        # Rebuilt listening models accept several 10 ms frames per run, which
        # needs about half the time. Other graphs accept one.
        self._max_frames = int(meta.get('max_frames', 1))
        shape = inputs[0].shape
        bins = shape[-2] if len(shape) >= 2 else None
        self._win_len = (bins-1)*2 if isinstance(bins,int) and bins>1 else round(self._model_sr*.02)
        if self._model_sr not in (8000,16000) or self._win_len != round(self._model_sr*.02):
            raise ValueError('Expected 8 or 16 kHz DPDFNet graph with 20 ms window')
        self._hop_size = self._win_len // 2
        s = np.sin(0.5 * np.pi * (np.arange(self._win_len) + 0.5) / (self._win_len / 2))
        self._window = np.sin(0.5 * np.pi * s * s).astype(np.float32)
        self.reset()

    def reset(self):
        self._state = self._initial_state.copy()
        self._in_buf = np.zeros(0, dtype=np.float32)
        self._out_buf = np.zeros(self._win_len, dtype=np.float32)

    def process(self, chunk, sample_rate=None):
        if sample_rate is not None and sample_rate != self._model_sr:
            raise ValueError('NativeStream requires native-rate input; use the app FIR converter')
        x = np.asarray(chunk, dtype=np.float32)
        if x.ndim != 1:
            raise ValueError('NativeStream requires mono input')
        if not x.size:
            return np.zeros(0, dtype=np.float32)
        self._in_buf = np.concatenate([self._in_buf, x])
        frames = []
        waiting = 1 + (len(self._in_buf) - self._win_len) // self._hop_size
        while waiting > 0:
            count = min(waiting, self._max_frames)
            starts = np.arange(count) * self._hop_size
            windowed = self._in_buf[starts[:, None] + np.arange(self._win_len)] * self._window
            spec = np.fft.rfft(windowed, n=self._win_len)
            ri = np.stack([spec.real.astype(np.float32), spec.imag.astype(np.float32)], axis=-1)
            enhanced, self._state = self.session.run(
                [self._out_spec, self._out_state],
                {self._in_spec: ri[np.newaxis], self._in_state: self._state})
            ri = enhanced[0]
            complex_frames = ri[..., 0] + 1j * ri[..., 1]
            for frame in (np.fft.irfft(complex_frames, n=self._win_len) * self._window).astype(np.float32):
                self._out_buf += frame
                frames.append(self._out_buf[:self._hop_size].copy())
                self._out_buf[:self._win_len-self._hop_size] = self._out_buf[self._hop_size:]
                self._out_buf[self._win_len-self._hop_size:] = 0.0
            self._in_buf = self._in_buf[count * self._hop_size:]
            waiting -= count
        return np.concatenate(frames) if frames else np.zeros(0, dtype=np.float32)

    def close(self):
        self.session = None


def verify_listening_models():
    """Exercise the actual bundled models before uninstalling the old runtime."""
    from .neural_stream import DPDF_MODEL_FILES, DPDF_MODEL_DIR, StreamBackend
    for key in DPDF_MODEL_FILES:
        for ms in (20,30,40):
            backend = StreamBackend('dpdfnet', packet_ms=ms, dpdf_model=key)
            try:
                for i in range(4):
                    y = backend.process(np.zeros(48*ms,dtype=np.float32))
                    if y.shape != (48*ms,) or not np.isfinite(y).all():
                        raise RuntimeError(f'Invalid bundled DPDFNet output: {key}')
                if backend.post_start_underflows:
                    raise RuntimeError(f'DPDFNet underflow: {key}')
            finally:
                backend.close()
