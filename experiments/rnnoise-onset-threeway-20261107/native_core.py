"""Authentic RNNoise C inference, using librnnoise.so bundled in the user-supplied pyrnnoise 0.4.5 wheel.

Function signatures and PCM normalization are identical to pyrnnoise.rnnoise.process_mono_frame.
The wheel bundles native pretrained RNNoise weights in the shared library.
"""
from pathlib import Path
import ctypes
import numpy as np
from scipy.signal import resample_poly

FS_IN = 8000
FS_NATIVE = 48000
HOP = 480
_LIB = ctypes.CDLL(str(Path(__file__).resolve().parent / 'native' / 'librnnoise.so'))
_LIB.rnnoise_create.argtypes = [ctypes.c_void_p]
_LIB.rnnoise_create.restype = ctypes.c_void_p
_LIB.rnnoise_destroy.argtypes = [ctypes.c_void_p]
_LIB.rnnoise_destroy.restype = None
_LIB.rnnoise_get_frame_size.argtypes = []
_LIB.rnnoise_get_frame_size.restype = ctypes.c_int
_LIB.rnnoise_process_frame.argtypes = [ctypes.c_void_p,ctypes.POINTER(ctypes.c_float),ctypes.POINTER(ctypes.c_float)]
_LIB.rnnoise_process_frame.restype = ctypes.c_float
assert _LIB.rnnoise_get_frame_size() == HOP

def native_stock(x, output_shift_frames=2):
    """Return aligned 8k stock RNNoise and 10 ms voice probabilities.

    Native input is 48 kHz mono, 16-bit integer PCM converted to float-valued
    [-32768,32767] samples for rnnoise_process_frame. The C model's RNNoise
    state is created once per *entire* recording and destroyed after inference.
    """
    x = np.asarray(x, np.float32)
    if x.ndim!=1 or not np.isfinite(x).all(): raise ValueError('Expected finite mono signal')
    n = len(x)
    x48 = resample_poly(x,6,1).astype(np.float32)
    # Add a few complete silence frames to flush RNNoise overlap handling
    x48 = np.pad(x48,(0,HOP*3+(-len(x48))%HOP))
    pcm = np.rint(np.clip(x48,-1,1)*32767).astype(np.int16)
    state=_LIB.rnnoise_create(None)
    if not state:raise RuntimeError('Native RNNoise state creation failed')
    outs=[];vad=[]
    try:
        for i in range(0,len(pcm),HOP):
            src=np.ascontiguousarray(pcm[i:i+HOP],dtype=np.float32)
            dst=np.zeros(HOP,dtype=np.float32)
            probability=_LIB.rnnoise_process_frame(state,dst.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),src.ctypes.data_as(ctypes.POINTER(ctypes.c_float)))
            # Match official pyrnnoise output quantization to int16, avoiding
            # any uint16 wrap on out-of-range native C samples.
            out_pcm=np.clip(dst.astype(np.int16).astype(np.float32),-32768,32767)/32768.0
            outs.append(out_pcm)
            vad.append(float(probability))
    finally:
        _LIB.rnnoise_destroy(state)
    out=np.concatenate(outs)
    shift=output_shift_frames*HOP
    aligned=out[shift:shift+n*6]
    if len(aligned)!=n*6:raise RuntimeError('Missing output samples')
    result=resample_poly(aligned,1,6).astype(np.float32)[:n]
    vad=np.asarray(vad[:int(np.ceil(n/80))],np.float32)
    if len(vad)!=int(np.ceil(n/80)):raise RuntimeError('Missing probability frames')
    return result,vad