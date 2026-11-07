"""Isolated smoke tests for native interposer and causal trigger scheduling."""
import ctypes,hashlib,os,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,'/mnt/data/rnnoise_threeway')
from native_core import native_stock
from rn_variants import get_onsets
LIB=Path(__file__).with_name('librn_gain_hook.so')
assert Path(os.environ.get('LD_PRELOAD','')).resolve()==LIB.resolve()
d=ctypes.CDLL(str(LIB))
d.rn_gain_set.argtypes=[ctypes.c_float]*6+[ctypes.c_int]
d.rn_temporal_set.argtypes=[ctypes.c_float]
d.rn_pitch_set.argtypes=[ctypes.c_float]
d.rn_schedule_set.argtypes=[ctypes.POINTER(ctypes.c_int),ctypes.c_int]
d.rn_gain_stats.argtypes=[ctypes.POINTER(ctypes.c_ulong)]*2

def setup(pitch=1,rho=0,floor=0,onsets=None):
 d.rn_gain_set(1,0,0,floor,.6,.65,4)
 d.rn_temporal_set(rho);d.rn_pitch_set(pitch)
 if onsets is None:d.rn_schedule_clear()
 else:
  onset_arr=np.array(onsets,np.int32)
  d.rn_schedule_set(onset_arr.ctypes.data_as(ctypes.POINTER(ctypes.c_int)),len(onset_arr))

x=np.random.default_rng(50).standard_normal(80000).astype('float32')*.05
setup();base,vad=native_stock(x)
assert hashlib.sha256(base.tobytes()).hexdigest()=='e280fe3b9e38c9c0a39014ac4e047623e22493147c78359c73032dcc0626a563'
setup(rho=.8);a,_=native_stock(x)
assert not np.array_equal(base,a), 'supplemental smoothing did not alter output'
setup(pitch=.5);b,_=native_stock(x)
assert not np.array_equal(base,b), 'pitch strength did not alter output'
# Native scheduled engine is bitwise identical with no interventions.
setup(floor=0,onsets=[2,10,20]);c,_=native_stock(x)
assert np.array_equal(base,c)
# Schedule with onset gain floor changes emitted audio and is counted.
setup(floor=.4,onsets=[10,20]);e,_=native_stock(x)
u,v=ctypes.c_ulong(),ctypes.c_ulong();d.rn_gain_stats(ctypes.byref(u),ctypes.byref(v))
assert not np.array_equal(base,e) and v.value==2, (u.value,v.value)
# Causal detector: independent white-noise sample does not trigger on average
# even while RNN VAD probabilities fluctuate; fixed seed and fixed threshold.
setup();noise_only=np.random.default_rng(18).normal(0,.05,8000*10).astype('float32')
_,p=native_stock(noise_only)
hits=get_onsets(noise_only,p)
assert len(hits)==0, hits
print('PASS: stock identity, temporal change, pitch change, no-op schedule, controlled onsets, fixed-seed noise false-positive')