"""Optional *user-supplied* radio-trained RNNoise model via native RNNoise C API.

No radio model or weights are bundled. Requires models/rnnoise_radio.bin
(a compatible RNNoise weights_blob.bin) and a matching RNNoise shared library.
There is no silent fallback to the pretrained model.
"""
from __future__ import annotations
import ctypes
from ctypes.util import find_library
import os
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
MODEL_FILE = HERE / 'models' / 'rnnoise_radio.bin'


def locate_library():
    env = os.getenv('SSB_RNNOISE_LIB', '').strip()
    if env:
        return env if Path(env).is_file() else None
    for filename in ('librnnoise.dylib', 'librnnoise.so', 'rnnoise.dll'):
        path = HERE / 'models' / filename
        if path.is_file():
            return str(path)
    return find_library('rnnoise')


def available():
    if not MODEL_FILE.is_file():
        return False, 'Add compatible trained weights as models/rnnoise_radio.bin'
    if MODEL_FILE.stat().st_size < 128:
        return False, 'Radio-trained model file is too small'
    library = locate_library()
    if not library:
        return False, 'A compatible librnnoise is required (SSB_RNNOISE_LIB or models/librnnoise.dylib)'
    try:
        lib = ctypes.CDLL(library)
        for name in ('rnnoise_model_from_file','rnnoise_model_free','rnnoise_create','rnnoise_destroy','rnnoise_process_frame','rnnoise_get_frame_size'):
            getattr(lib, name)
    except (OSError, AttributeError) as e:
        return False, 'RNNoise library cannot load a custom model: '+str(e)
    return True, 'Custom model file and native library found; audio inference not yet verified'


class RadioRNNoise:
    """One model and state per audio stream. Always 48 kHz, 480-sample frames."""
    def __init__(self):
        ok, reason = available()
        if not ok:
            raise RuntimeError('Radio-trained RNNoise unavailable: '+reason)
        self.lib=ctypes.CDLL(locate_library())
        lib=self.lib
        lib.rnnoise_model_from_file.argtypes=[ctypes.c_void_p]
        lib.rnnoise_model_from_file.restype=ctypes.c_void_p
        lib.rnnoise_model_free.argtypes=[ctypes.c_void_p]
        lib.rnnoise_create.argtypes=[ctypes.c_void_p]
        lib.rnnoise_create.restype=ctypes.c_void_p
        lib.rnnoise_destroy.argtypes=[ctypes.c_void_p]
        lib.rnnoise_process_frame.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p]
        lib.rnnoise_process_frame.restype=ctypes.c_float
        lib.rnnoise_get_frame_size.restype=ctypes.c_int
        if lib.rnnoise_get_frame_size()!=480:
            raise RuntimeError('Incompatible RNNoise library frame size (expected 480 samples)')
        # Keep C FILE* open through the lifetime of state, per RNNoise model API.
        c=ctypes.CDLL(None)
        c.fopen.argtypes=[ctypes.c_char_p,ctypes.c_char_p];c.fopen.restype=ctypes.c_void_p
        c.fclose.argtypes=[ctypes.c_void_p];c.fclose.restype=ctypes.c_int
        self.c=c;self.fp=None;self.model=None;self.state=None
        try:
            self.fp=c.fopen(os.fsencode(MODEL_FILE),b'rb')
            if not self.fp:raise RuntimeError('Cannot open radio model weights')
            self.model=lib.rnnoise_model_from_file(self.fp)
            if not self.model:raise RuntimeError('RNNoise rejected model: weights format or architecture incompatible')
            self.state=lib.rnnoise_create(self.model)
            if not self.state:raise RuntimeError('RNNoise could not initialize the radio model')
        except BaseException:
            self.close()
            raise

    def process(self, samples):
        x=np.asarray(samples,dtype=np.float32)
        if x.shape!=(480,) or not np.all(np.isfinite(x)):
            raise ValueError('Radio RNNoise expects a finite mono 480-sample frame')
        x=np.ascontiguousarray(np.clip(x,-1.,1.)*32767,dtype=np.float32)
        y=np.empty(480,dtype=np.float32)
        self.lib.rnnoise_process_frame(self.state,ctypes.c_void_p(y.ctypes.data),ctypes.c_void_p(x.ctypes.data))
        return y/32768.0

    def close(self):
        if getattr(self,'state',None):self.lib.rnnoise_destroy(self.state);self.state=None
        if getattr(self,'model',None):self.lib.rnnoise_model_free(self.model);self.model=None
        if getattr(self,'fp',None):self.c.fclose(self.fp);self.fp=None
