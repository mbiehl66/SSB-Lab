#!/usr/bin/env python3
"""Off-air CW spectral audit from published 2021 Italian 7.036 MHz QSO recording.
Source: https://swling.com/blog/2021/11/large-archive-of-cw-off-air-recordings-from-italy/
Audio: 20211121_i8qfk-iz8vkw-iu1mry_paddle_7036-khz.mp3
Do not treat broadband SNR or MP3 floor as CW emission.
"""
import sys, json, math
import numpy as np
from scipy.io import wavfile
from scipy.signal import stft,find_peaks,welch
from scipy.ndimage import median_filter
sr,data=wavfile.read(sys.argv[1])
if data.ndim>1:data=data.mean(axis=1)
data=data.astype(np.float32)/32768
print('duration_s',round(len(data)/sr,2),'sample_rate',sr,'rms',float(np.sqrt(np.mean(data**2))),flush=True)
# keyed carrier candidates ranked by frequency prominence, multiple 16 s windows
candidates=[]
for start in np.arange(0,len(data)/sr-15,12):
 x=data[int(start*sr):int((start+16)*sr)]
 hz,ts,z=stft(x,fs=sr,nperseg=1024,noverlap=896,boundary=None)
 pp=(np.abs(z).astype(np.float32)**2)
 mask=(hz>=250)&(hz<=2200)
 freq=hz[mask]; sub=pp[mask]
 onp=np.quantile(sub,.9,axis=1)
 ratios=[]
 for i,f in enumerate(freq):
  flank=onp[(np.abs(freq-f)>=55)&(np.abs(freq-f)<=180)]
  ratios.append(onp[i]/max(np.median(flank),1e-12))
 ratios=np.asarray(ratios)
 peaks,_=find_peaks(10*np.log10(ratios+1e-12),height=8,distance=4,prominence=4)
 for ind in peaks:
  env=sub[ind]
  th=np.quantile(env,.15)+.35*(np.quantile(env,.95)-np.quantile(env,.15))
  gate=env>th
  rate=np.count_nonzero(np.diff(gate.astype(int)))/(len(x)/sr)
  duty=float(np.mean(gate))
  # reject candidates almost continuously on or almost continuously off
  if 1.8<=rate<=27 and 0.07<=duty<=0.9:
   candidates.append(dict(start_s=int(start),f_hz=float(freq[ind]),prom_db=round(float(10*np.log10(ratios[ind])),2),keying_transitions_hz=round(float(rate),2),duty=round(duty,2)))
# Print strongest 80 with distinct 16s segments; will be reviewed before treating them as Morse.
candidates.sort(key=lambda p:p['prom_db'],reverse=True)
print('CANDIDATES_TOP',json.dumps(candidates[:80]),flush=True)
json.dump(dict(duration_s=len(data)/sr,candidates=candidates),open('candidate_cw_segments.json','w'),indent=2)
