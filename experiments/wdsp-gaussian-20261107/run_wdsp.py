"""Isolated Linux port of the original WDSP 2.11 neural noise reduction, without SDR host."""
from pathlib import Path
import ctypes as C
import numpy as np
from scipy.signal import resample_poly
BASE=Path(__file__).resolve().parent
lib=C.CDLL(str(BASE/'linux/libwdsp_nnr.so'))
lib.SetNNRModelPathSlot.argtypes=[C.c_int,C.c_char_p]
lib.nnet_probe_slot.argtypes=[C.c_int]+[C.POINTER(C.c_int)]*5+[C.POINTER(C.c_double)]*2
lib.nnet_probe_slot.restype=C.c_int
lib.create_nnr.argtypes=[C.c_int,C.c_int,C.c_int,C.POINTER(C.c_double),C.POINTER(C.c_double),C.c_int,C.c_double,C.c_int]
lib.create_nnr.restype=C.c_void_p
lib.setModel_nnr.argtypes=[C.c_void_p,C.c_int];lib.setModel_nnr.restype=C.c_int
lib.getDelay_nnr.argtypes=[C.c_void_p];lib.getDelay_nnr.restype=C.c_int
lib.xnnr.argtypes=[C.c_void_p,C.c_int]
lib.destroy_nnr.argtypes=[C.c_void_p]
lib.wdsp_set_identity_nnr.argtypes=[C.c_void_p,C.c_int]
for slot in [0,1]:lib.SetNNRModelPathSlot(slot,str(BASE/f'linux/wdsp_nnr_{slot}.bin').encode())

def models():
 for slot in (0,1):
  v=[C.c_int() for _ in range(5)];b=[C.c_double() for _ in range(2)]
  ok=lib.nnet_probe_slot(slot,*(C.byref(x) for x in v),*(C.byref(x) for x in b));print('slot',slot,'valid',ok,'bins rate fft hop lookahead',*[z.value for z in v],'band',*[z.value for z in b]);

def process(x,slot=0,mask_floor_db=-20.,samplerate=16000, block=256,align=True, identity=False):
 x=np.asarray(x,dtype=np.float64)
 if samplerate!=16000: raise ValueError('Use 16 kHz WDSP native model sample rate')
 inp=np.zeros(2*block,np.float64);out=np.zeros_like(inp)
 h=lib.create_nnr(1,0,block,inp.ctypes.data_as(C.POINTER(C.c_double)),out.ctypes.data_as(C.POINTER(C.c_double)),16000,float(mask_floor_db),0)
 if not h:raise RuntimeError('create_nnr returned NULL')
 try:
  if identity:lib.wdsp_set_identity_nnr(h,1)
  if slot!=0:
   actual=lib.setModel_nnr(h,int(slot))
   if actual!=slot:raise RuntimeError('Model slot unavailable')
  reported_delay=lib.getDelay_nnr(h)
  delay=reported_delay-block  # measured exact sample-domain delay of xnnr block-callback stream (do not use getDelay directly)
  # append silence to flush lookahead and FIFO, remove latency during scoring
  length=len(x)
  padded=np.pad(x,(0,delay+block+((block-(length+delay)%block)%block)))
  buf=np.zeros(len(padded),np.float64)
  for j in range(0,len(padded),block):
   inp[::2]=padded[j:j+block];inp[1::2]=0.
   lib.xnnr(h,0); buf[j:j+block]=out[::2]
  if align:buf=buf[delay:delay+length]
  else:buf=buf[:length]
  return buf,delay
 finally:lib.destroy_nnr(h)
if __name__=='__main__':
 import sys,time
 models();t=time.time();x=np.zeros(16000,dtype=np.float64);x[3000:6000]=0.03*np.sin(np.arange(3000)*2*np.pi*420/16000)
 for sl in [0,1]:
  t=time.time();z,delay=process(x,sl);print('slot',sl,'delay',delay,'rms',np.sqrt(np.mean(z*z)),'diff',np.max(np.abs(z-x)),'time',time.time()-t,'max',max(z),min(z),flush=True)