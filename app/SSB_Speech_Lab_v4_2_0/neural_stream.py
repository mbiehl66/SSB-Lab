"""Stateful, *causal* neural audio backends for browser streaming at 48 kHz.

The app does not install or download models silently. Backend output has one
sample per input sample; unavoidable model lookahead is reported in the README.
"""
from __future__ import annotations
import importlib.util
import os
from pathlib import Path
from importlib import metadata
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
    from radio_rnnoise import available
    ok, detail = available()
    return {'installed': ok, 'detail': detail}


class StreamBackend:
    """Create a new independent RNN state for each uninterrupted playback."""
    def __init__(self, engine, packet_ms=DEFAULT_PACKET_MS, model_variant="pretrained"):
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
            import dpdfnet
            # EXPERIMENTAL BRANCH: require the SSB-trained DPDFNet-8 16 kHz
            # checkpoint. The stock dpdfnet8 weights MUST NOT be a fallback.
            # The user's trained model is not included in this GitHub branch;
            # select it by a verified local path and preserve its provenance.
            checkpoint = os.environ.get("SSB_DPDF8_16K_TRAINED_ONNX")
            if not checkpoint:
                raise RuntimeError(
                    "Trained DPDFNet-8 16 kHz checkpoint not configured. "
                    "Set SSB_DPDF8_16K_TRAINED_ONNX to the trained ONNX file. "
                    "Do not use stock dpdfnet8 for this benchmark."
                )
            trained_path = Path(checkpoint).expanduser().resolve(strict=True)
            if not trained_path.is_file() or trained_path.suffix.lower() != ".onnx":
                raise ValueError("Trained checkpoint must be an existing ONNX file")
            # The StreamEnhancer API supports an explicit custom ONNX path.
            self.model = dpdfnet.StreamEnhancer(model='dpdfnet8', onnx_path=trained_path)
            self.model_name = 'DPDFNet-8 16 kHz (SSB-trained checkpoint)'
            self.model_checkpoint = str(trained_path)
        elif model_variant == 'radio':
            from radio_rnnoise import RadioRNNoise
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
            # StreamEnhancer buffers internally and accepts arbitrary chunk
            # sizes. Feed the transport packet whole: slicing it into 10-ms
            # pieces forces librosa to resample every 480-sample piece without
            # filter state, which measured -2.4 dB and lost 0.10 correlation
            # against the native 20-ms path. Output is one hop per frame.
            y = np.asarray(self.model.process(x, sample_rate=SAMPLE_RATE),
                           dtype=np.float32).reshape(-1)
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
