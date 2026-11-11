"""ctypes binding for the libspecbleach 0.4.1 evaluation shim."""
import ctypes as C
from pathlib import Path
import numpy as np

BASE = Path(__file__).resolve().parent
_lib = C.CDLL(str(BASE / 'libspecbleach_shim.dylib'))

_lib.sb_version.restype = C.c_char_p
_lib.sb_init.argtypes = [C.c_uint32, C.c_float, C.c_uint32]
_lib.sb_init.restype = C.c_void_p
_lib.sb_free.argtypes = [C.c_void_p]
_lib.sb_configure.argtypes = [C.c_void_p] + [C.c_float, C.c_float, C.c_int, C.c_float,
                                              C.c_float, C.c_int, C.c_int, C.c_float,
                                              C.c_float, C.c_float, C.c_float, C.c_int,
                                              C.c_float]
_lib.sb_configure.restype = C.c_int
_lib.sb_process.argtypes = [C.c_void_p, C.c_uint32, C.POINTER(C.c_float), C.POINTER(C.c_float)]
_lib.sb_process.restype = C.c_int
for fn in ('sb_latency', 'sb_frame', 'sb_hop', 'sb_fft'):
    getattr(_lib, fn).argtypes = [C.c_void_p]
    getattr(_lib, fn).restype = C.c_uint32
_lib.sb_params_size.restype = C.c_uint32

VERSION = _lib.sb_version().decode()
PARAMS_SIZE = _lib.sb_params_size()

# SpecbleachSmoothingMode: 0 = temporal, 1 = NLM 2D (+DFTT) as documented in 0.4.1
SMOOTH_TEMPORAL = 0
SMOOTH_NLM2D = 1
# SpecbleachNoiseEstimationMethod
NOISE_MEDIAN = 0
NOISE_SPECTRAL_GATING = 1
NOISE_NONE = 2


def process(x, sample_rate=8000, frame_ms=20.0, low_latency=False, *,
            reduction_gain=0.1, smoothing_factor=0.5, smoothing_mode=SMOOTH_TEMPORAL,
            dftt_strength=1.0, whitening_factor=0.0, adaptive_noise=True,
            noise_method=NOISE_SPECTRAL_GATING, masking_depth=0.0,
            suppression_strength=0.5, aggressiveness=0.0, tonal_reduction_gain=0.5,
            transient_protection=False, noise_profile_scale=1.0, return_meta=False):
    """Run one clip through a fresh instance; returns float32 output (same length)."""
    x = np.ascontiguousarray(x, dtype=np.float32)
    h = _lib.sb_init(int(sample_rate), float(frame_ms),
                     1 if low_latency else 0)
    if not h:
        raise RuntimeError('specbleach initialize failed')
    try:
        ok = _lib.sb_configure(h, float(reduction_gain), float(smoothing_factor),
                               int(smoothing_mode), float(dftt_strength),
                               float(whitening_factor), int(bool(adaptive_noise)),
                               int(noise_method), float(masking_depth),
                               float(suppression_strength), float(aggressiveness),
                               float(tonal_reduction_gain),
                               int(bool(transient_protection)), float(noise_profile_scale))
        if not ok:
            raise RuntimeError('specbleach load_parameters failed')
        latency = _lib.sb_latency(h)
        out = np.zeros_like(x)
        pad = np.zeros(len(x) + int(latency) + 4096, dtype=np.float32)
        pad[:len(x)] = x
        y = np.zeros_like(pad)
        if not _lib.sb_process(h, C.c_uint32(len(pad)),
                               pad.ctypes.data_as(C.POINTER(C.c_float)),
                               y.ctypes.data_as(C.POINTER(C.c_float))):
            raise RuntimeError('specbleach process failed')
        if return_meta:
            return y[:len(x)], {'latency': latency, 'frame': _lib.sb_frame(h),
                                'hop': _lib.sb_hop(h), 'fft': _lib.sb_fft(h)}
        return y[:len(x)]
    finally:
        _lib.sb_free(h)
