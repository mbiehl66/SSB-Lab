"""ONNX sessions and STFT tensor preparation for DeepCW."""
from __future__ import annotations
import json
import math
import threading
import numpy as np
from pathlib import Path

MODEL_DIR = Path(__file__).resolve().parent / 'models' / 'deepcw'

_sessions = None
_sessions_lock = threading.Lock()

def available():
    """True when the models and onnxruntime are present (does not load them)."""
    try:
        import onnxruntime  # noqa: F401
    except Exception:
        return False
    return all((MODEL_DIR / name).is_file()
               for name in ('model.onnx', 'model_narrow.onnx',
                            'model.onnx.json', 'model_narrow.onnx.json'))


def _load_sessions():
    global _sessions
    with _sessions_lock:
        if _sessions is not None:
            return _sessions
        import onnxruntime as ort
        wide_meta = json.loads((MODEL_DIR / 'model.onnx.json').read_text())
        narrow_meta = json.loads((MODEL_DIR / 'model_narrow.onnx.json').read_text())
        wide = ort.InferenceSession(str(MODEL_DIR / 'model.onnx'),
                                    providers=['CPUExecutionProvider'])
        narrow = ort.InferenceSession(str(MODEL_DIR / 'model_narrow.onnx'),
                                      providers=['CPUExecutionProvider'])
        _sessions = {'wide': wide, 'narrow': narrow,
                     'wide_meta': wide_meta, 'narrow_meta': narrow_meta}
        return _sessions


def _runtime_meta(meta, input_rate):
    """Retune the model's STFT contract to the incoming sample rate.

    The model was trained on 12.5 Hz bins and 15 ms frames. Keeping that
    time-frequency tiling at 48 kHz (3840-point FFT, 720-sample hop) produces
    the same spectrogram the model sees after its 3.2 kHz front end, without a
    resampler that would discard carriers above 1.5 kHz.
    """
    tuned = dict(meta)
    tuned['sample_rate'] = int(input_rate)
    tuned['fft_length'] = int(round(input_rate / 12.5))
    tuned['win_length'] = tuned['fft_length']
    tuned['hop_length'] = int(round(input_rate * 0.015))
    tuned['output_time_stride'] = 2
    return tuned



def _hann(length):
    return (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(length) / length)).astype(np.float64)


def _spectrogram(audio, meta, bin_indices):
    fft_length = int(meta['fft_length'])
    hop = int(meta['hop_length'])
    win_length = int(meta.get('win_length') or fft_length)
    audio = np.asarray(audio, dtype=np.float32)
    if audio.size < fft_length:
        raise ValueError(f'Audio is too short for fft_length={fft_length}')
    pad = fft_length // 2
    padded = np.pad(audio, (pad, pad), mode='reflect')
    frames = 1 + (padded.size - fft_length) // hop
    view = np.lib.stride_tricks.sliding_window_view(padded, fft_length)[::hop][:frames]
    window = np.zeros(fft_length, dtype=np.float64)
    window[:win_length] = _hann(win_length)
    spectrum = np.fft.rfft(view * window, axis=1)
    values = np.abs(spectrum[:, bin_indices]).astype(np.float64)

    quantile = float(meta.get('noise_level_quantile', 0.9))
    sorted_values = np.sort(values.ravel())
    if sorted_values.size:
        rayleigh = math.sqrt(-2 * math.log(1 - quantile))
        index = int(math.floor(quantile * (sorted_values.size - 1)))
        noise = max(sorted_values[index] / max(rayleigh, 1e-9),
                    sorted_values[-1] * 1e-3, 1e-5)
        values = np.log1p(values / max(noise, 1e-12))
    return values.astype(np.float32)


def _wide_tensor(audio, meta):
    bin_hz = float(meta['sample_rate']) / float(meta['fft_length'])
    start = math.ceil(float(meta['spectrogram_min_freq_hz']) / bin_hz)
    stop = math.floor(float(meta['spectrogram_max_freq_hz']) / bin_hz) + 1
    bins = list(range(start, stop))
    if len(bins) != int(meta['spectrogram_frequency_bins']):
        raise RuntimeError(f'Wide bin count {len(bins)} != metadata {meta["spectrogram_frequency_bins"]}')
    data = _spectrogram(audio, meta, bins)
    return data.reshape(1, 1, data.shape[0], data.shape[1])


def _narrow_tensor(audio, meta, carrier_hz):
    if not np.isfinite(carrier_hz):
        raise ValueError(f'Invalid carrier frequency: {carrier_hz}')
    bin_hz = float(meta['sample_rate']) / float(meta['fft_length'])
    target = int(round(carrier_hz / bin_hz))
    limit = int(meta['fft_length']) // 2
    bins = [max(0, min(limit, target + delta)) for delta in (-1, 0, 1)]
    data = _spectrogram(audio, meta, bins)
    return data.reshape(1, 1, data.shape[0], data.shape[1])


def _run(session, meta, tensor):
    name = meta['onnx_input_name']
    output = session.run([meta['onnx_output_name']], {name: tensor})[0]
    return np.asarray(output, dtype=np.float32)
