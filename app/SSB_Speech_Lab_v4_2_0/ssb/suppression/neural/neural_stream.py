"""Stateful, *causal* neural audio backends for browser streaming at 48 kHz.

The app does not install or download models silently. Backend output has one
sample per input sample; unavoidable model lookahead is reported in the README.
"""
from __future__ import annotations
import importlib.util
from importlib import metadata
import os
# The official ONNX Runtime builds enable Microsoft 1DS telemetry by default.
# Set this before dpdfnet imports ONNX Runtime; see ONNX Runtime's Privacy.md.
os.environ['ORT_DISABLE_TELEMETRY'] = '1'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
from pathlib import Path
import numpy as np

SAMPLE_RATE = 48000
HOP_SIZE = 480  # 10 ms at 48 kHz; common neural frame hop
DEFAULT_PACKET_MS = 20
PACKET_MS_CHOICES = (20, 30, 40)
PACKET_SIZE = SAMPLE_RATE * DEFAULT_PACKET_MS // 1000

def packet_samples(packet_ms):
    if type(packet_ms) is not int or packet_ms not in PACKET_MS_CHOICES:
        raise ValueError('Neural block duration must be 20, 30, or 40 ms')
    return SAMPLE_RATE * packet_ms // 1000
ENGINE_PACKAGES = {
    'dpdfnet': ('dpdfnet', 'dpdfnet'),
    'rnnoise': ('pyrnnoise', 'pyrnnoise'),
}


def installed_models():
    status = {}
    for engine, (module, package) in ENGINE_PACKAGES.items():
        ready = importlib.util.find_spec(module) is not None
        try:
            ver = metadata.version(package)
        except metadata.PackageNotFoundError:
            ver = None
        status[engine] = {'installed': ready, 'version': ver,
                          'install': f'python -m pip install {package}'}
    return status


def radio_model_status():
    from .radio_rnnoise import available
    ok, detail = available()
    return {'installed': ok, 'detail': detail}


DPDF_MODEL_DIR = Path(__file__).resolve().parent / 'models'
DPDF_SSB_MODEL = DPDF_MODEL_DIR / 'dpdfnet8_ssb_step1000.onnx'
DPDF_HIGH_MODEL = DPDF_MODEL_DIR / 'dpdfnet2_highrange_step25.onnx'
DPDF_MODEL_FILES = {
    'dpdfnet2': ('dpdfnet2_highrange_step25.onnx', 'DPDFNet-2 · high-range (16 kHz)'),
    'dpdfnet8': ('dpdfnet8_ssb_step1000.onnx', 'DPDFNet-8 · SSB-trained (16 kHz)'),
}


def dpdf_model_status():
    return {key: {'available': (DPDF_MODEL_DIR / filename).is_file(), 'name': name}
            for key, (filename, name) in DPDF_MODEL_FILES.items()}


def _dpdf_model_choice(selected=None):
    """Return the chosen 16 kHz app model or a supported legacy selection."""
    choice = (selected or os.environ.get('SSB_LAB_DPDF_MODEL', 'auto')).strip() or 'auto'
    lowered = choice.lower()
    if lowered in DPDF_MODEL_FILES:
        filename, _ = DPDF_MODEL_FILES[lowered]
        path = DPDF_MODEL_DIR / filename
        if not path.is_file():
            raise RuntimeError(f'DPDFNet model file not found: {path}')
        return 'dpdfnet8', path
    if lowered == '8k':
        return 'dpdfnet8_8khz', None
    if lowered == '16k':
        return 'dpdfnet8', None
    if lowered.endswith('.onnx'):
        path = Path(choice).expanduser()
        if not path.is_file():
            raise RuntimeError(f'DPDFNet ONNX file not found: {path}')
        return 'dpdfnet8', path
    if lowered not in ('auto', '16k-ssb'):
        raise RuntimeError('DPDFNet model must be dpdfnet2, dpdfnet8, auto, 16k-ssb, 8k, 16k or an .onnx path')
    # The app default is the high-range DPDFNet-2 checkpoint. Keep legacy
    # 16k-ssb/auto configuration usable when a model is explicitly selected
    # through the environment, but otherwise use the trained app default.
    if selected is None and os.environ.get('SSB_LAB_DPDF_MODEL'):
        if DPDF_SSB_MODEL.is_file():
            return 'dpdfnet8', DPDF_SSB_MODEL
        return 'dpdfnet8_8khz', None
    if DPDF_HIGH_MODEL.is_file():
        return 'dpdfnet8', DPDF_HIGH_MODEL
    raise RuntimeError(f'DPDFNet-2 high-range model file is missing: {DPDF_HIGH_MODEL}')


class _FirRate:
    """Integer-ratio 48 kHz converter with continuous FIR state.

    A 255-tap Kaiser low-pass rejects content above the model Nyquist by more
    than 40 dB.  The filter group delay is ~2.7 ms in each direction, far less
    than a 60 ms high-quality soxr stream, and the state survives packets.
    """
    def __init__(self, native_sr):
        from scipy.signal import firwin
        self.native_sr = native_sr
        self.factor = SAMPLE_RATE // native_sr
        self.taps = firwin(255, 0.45 * SAMPLE_RATE / self.factor,
                           fs=SAMPLE_RATE, window=('kaiser', 8.0)).astype(np.float32)
        # Zero-stuffing attenuates by the interpolation factor; compensate it.
        self.taps_up = self.taps * self.factor
        self.zi_down = np.zeros(len(self.taps) - 1, dtype=np.float32)
        self.zi_up = np.zeros(len(self.taps_up) - 1, dtype=np.float32)

    def down(self, audio):
        from scipy.signal import lfilter
        y, self.zi_down = lfilter(self.taps, [1.0],
                                  np.asarray(audio, dtype=np.float32),
                                  zi=self.zi_down)
        return y[::self.factor]

    def up(self, audio):
        from scipy.signal import lfilter
        x = np.asarray(audio, dtype=np.float32)
        if not len(x):
            return x
        stuffed = np.zeros(len(x) * self.factor, dtype=np.float32)
        stuffed[::self.factor] = x
        y, self.zi_up = lfilter(self.taps_up, [1.0], stuffed, zi=self.zi_up)
        return y


class StatefulDpdfStream:
    """DPDFNet with continuous resampling instead of per-packet conversion.

    dpdfnet.StreamEnhancer calls librosa.resample() on every process() chunk.
    That filter has no cross-call state, so a 20 ms packet boundary creates a
    discontinuity at 8 and 16 kHz.  Keep the converter state across packets on
    both sides of the model; StreamEnhancer then runs at its native rate and
    performs no resampling of its own.
    """
    def __init__(self, model_name, onnx_path=None):
        import dpdfnet
        kwargs = {'model': model_name}
        if onnx_path is not None:
            kwargs['onnx_path'] = str(onnx_path)
        self.model = dpdfnet.StreamEnhancer(**kwargs)
        self.native_sr = int(getattr(self.model, '_model_sr'))
        if onnx_path is not None:
            self.model_name = 'DPDFNet-8 · SSB-trained (16 kHz)'
        else:
            self.model_name = 'DPDFNet-8 16 kHz' if self.native_sr == 16000 else 'DPDFNet-8 8 kHz'
        self.rate = _FirRate(self.native_sr)

    def process(self, audio):
        native_in = self.rate.down(audio)
        if not len(native_in):
            return np.zeros(0, dtype=np.float32)
        native_out = self.model.process(np.ascontiguousarray(native_in, dtype=np.float32),
                                        sample_rate=self.native_sr)
        if not len(native_out):
            return np.zeros(0, dtype=np.float32)
        return self.rate.up(native_out)

    def reset(self):
        self.model.reset()

    def close(self):
        close = getattr(self.model, 'close', None)
        if callable(close):
            close()


class StreamBackend:
    """Create a new independent RNN state for each uninterrupted playback."""
    def __init__(self, engine, packet_ms=DEFAULT_PACKET_MS, model_variant="pretrained", dpdf_model=None):
        self.packet_size = packet_samples(packet_ms)
        if engine not in ENGINE_PACKAGES:
            raise ValueError('Unknown neural engine')
        if model_variant not in ('pretrained', 'radio'):
            raise ValueError('Unknown RNNoise model variant')
        if engine != 'rnnoise' and model_variant != 'pretrained':
            raise ValueError('Only RNNoise supports radio model selection')
        self.model_variant = model_variant
        self.engine = engine
        self.pending = np.empty(0, dtype=np.float32)
        self.started = False
        self.startup_padding = 0
        self.post_start_underflows = 0
        self.model_peak = 0.0
        self.model_above_one = 0
        if engine == 'dpdfnet':
            # The SSB fine-tune keeps the 16 kHz model's clean high band but
            # preserves real SSB speech; the pretrained 16 kHz checkpoint mutes
            # it. The 8 kHz model remains the fallback when the fine-tune file
            # is absent.
            model_name, onnx_path = _dpdf_model_choice(dpdf_model)
            self.model = StatefulDpdfStream(model_name, onnx_path)
            if onnx_path is not None and onnx_path.name == DPDF_MODEL_FILES['dpdfnet2'][0]:
                self.model.model_name = DPDF_MODEL_FILES['dpdfnet2'][1]
            self.model_name = self.model.model_name
        elif model_variant == 'radio':
            from .radio_rnnoise import RadioRNNoise
            self.model = RadioRNNoise()
            self.model_name = 'RNNoise radio-trained (external weights, 48 kHz)'
        else:
            from pyrnnoise import RNNoise
            self.model = RNNoise(sample_rate=48000)
            self.model_name = 'RNNoise pretrained (48 kHz)'

    def process(self, audio):
        x = np.asarray(audio, dtype=np.float32)
        if x.ndim != 1 or x.size != self.packet_size or not np.isfinite(x).all():
            raise ValueError(f'Expected {self.packet_size} finite mono float32 samples')
        if self.engine == 'dpdfnet':
            # StatefulDpdfStream converts 48 kHz to the model rate and back
            # with continuous filter state; the model itself runs natively.
            y = np.asarray(self.model.process(x), dtype=np.float32).reshape(-1)
        elif self.model_variant == 'radio':
            # Native RNNoise model state is carried across contiguous 10 ms frames.
            frames = [self.model.process(x[i:i+HOP_SIZE])
                      for i in range(0,self.packet_size,HOP_SIZE)]
            y = np.concatenate(frames)
        else:
            # pyrnnoise.denoise_frame requires the channel state populated by
            # denoise_chunk(). Calling denoise_frame() first fails because the
            # package initializes self.channels in denoise_chunk(). Keep one
            # RNNoise instance per session so its RNN state is continuous.
            pcm = np.rint(np.clip(x, -1., 1.) * 32767).astype(np.int16)
            frames = []
            for _, frame in self.model.denoise_chunk(pcm.reshape(1, self.packet_size)):
                arr = np.asarray(frame)
                if arr.size != HOP_SIZE:
                    raise RuntimeError(f'RNNoise frame length {arr.size}, expected {HOP_SIZE}')
                # Most pyrnnoise versions return int16. Some wrappers produce
                # normalized float32. Handle both without an accidental 90 dB
                # attenuation of already-normalized audio.
                if np.issubdtype(arr.dtype, np.integer):
                    arr = arr.astype(np.float32) / 32768.0
                else:
                    arr = arr.astype(np.float32)
                    if np.max(np.abs(arr)) > 1.5:
                        arr = arr / 32768.0
                frames.append(arr.reshape(-1))
            if len(frames) != self.packet_size // HOP_SIZE:
                raise RuntimeError(f'RNNoise emitted {len(frames)} frames, expected {self.packet_size // HOP_SIZE}')
            y = np.concatenate(frames)
        z = np.asarray(y, dtype=np.float32).reshape(-1)
        if not np.isfinite(z).all():
            raise RuntimeError('Neural inference returned non-finite audio')
        # Preserve the real model waveform: clipping here creates additional
        # harmonic distortion BEFORE the browser's final peak limiter.
        # Floating-point Web Audio can carry >1 internally; the final output
        # worklet provides continuously bounded peak protection.
        if z.size > self.packet_size * 3:
            raise RuntimeError('Neural backend returned an unexpectedly long block')
        if z.size:
            self.model_peak=max(self.model_peak,float(np.max(np.abs(z))))
            self.model_above_one+=int(np.count_nonzero(np.abs(z)>1))
            if self.model_peak > 64:
                raise RuntimeError('Neural model returned implausibly large samples')
        if z.size:
            self.pending = np.concatenate((self.pending, z))
        if self.pending.size >= self.packet_size:
            out, self.pending = self.pending[:self.packet_size], self.pending[self.packet_size:]
        elif not self.started:
            shortage = self.packet_size - self.pending.size
            # Only a single model startup window may be absent. Padding must
            # never recur after startup; it would create audible discontinuities.
            if shortage > 2*HOP_SIZE:
                raise RuntimeError(f'Excessive neural startup underflow: {shortage} samples')
            out = np.pad(self.pending,(shortage,0))
            self.startup_padding = shortage
            self.pending = np.empty(0,dtype=np.float32)
        else:
            self.post_start_underflows+=1
            raise RuntimeError(f'Neural steady-state underflow: missing {self.packet_size-self.pending.size} samples; no silence inserted')
        self.started = True
        if out.size != self.packet_size:
            raise RuntimeError('Neural backend returned incorrect packet size')
        return np.ascontiguousarray(out if self.engine == 'dpdfnet' else np.clip(out,-1,1),dtype=np.float32)

    def close(self):
        close = getattr(self.model, 'close', None)
        if callable(close):
            close()
