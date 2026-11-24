#!/usr/bin/env python3
"""Capture a short USB CODEC sample in memory and classify AF versus 12 kHz IF."""
import argparse,json,time
import numpy as np
import sounddevice as sd
from scipy.signal import welch
p=argparse.ArgumentParser();p.add_argument('--device',type=int,required=True);p.add_argument('--seconds',type=float,default=15);p.add_argument('--out',required=True);a=p.parse_args()
chunks=[];overflows=0;callbacks=0

def cb(indata,frames,timing,status):
    global overflows,callbacks
    callbacks+=1;overflows+=bool(status.input_overflow)
    chunks.append(indata[:,0].copy())

with sd.InputStream(device=a.device,channels=1,samplerate=48000,blocksize=512,dtype='float32',latency='low',callback=cb):
    time.sleep(a.seconds)
x=np.concatenate(chunks) if chunks else np.empty(0,np.float32)
if not len(x):raise SystemExit('No USB audio samples captured')
f,pw=welch(x,48000,nperseg=8192,noverlap=4096)
def power(lo,hi):
    m=(f>=lo)&(f<hi)
    return float(np.trapezoid(pw[m],f[m])) if m.any() else 0.0
p_lo=power(200,4000);p_if=power(9500,14500);p_total=power(0,22000)
peakband=(f>=200)&(f<20000);peak_hz=float(f[peakband][np.argmax(pw[peakband])]) if peakband.any() else None
if p_total<1e-12:mode='ambiguous_near_silence'
elif p_if/p_total>.60 and p_if>2*p_lo:mode='likely_12kHz_IF'
elif p_lo/p_total>.65 and p_lo>2*p_if:mode='likely_AF'
else:mode='ambiguous'
r={'duration_s':len(x)/48000,'samples':len(x),'callbacks':callbacks,'input_overflow_callbacks':overflows,'rms':float(np.sqrt(np.mean(x*x))),
   'peak_abs':float(np.max(np.abs(x))),'peak_spectral_hz':peak_hz,'power_200_4000':p_lo,'power_9500_14500':p_if,'power_0_22000':p_total,
   'fractions':{'audio_200_4000':p_lo/max(p_total,1e-30),'if_9500_14500':p_if/max(p_total,1e-30)},'classification':mode,
   'decision_rule':'IF only if 9.5–14.5 kHz energy >60% total and >2x 200–4000 Hz; AF only if converse energy >65%; otherwise ambiguous',
   'retained_pcm':'false; live sample discarded after band-power summary'}
open(a.out,'w').write(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
