#!/usr/bin/env python3
"""Off-air CW/beacon audio spectral measurements (not RF emission masks)."""
import sys,json
import numpy as np
from scipy.io import wavfile
from scipy.signal import welch,find_peaks,stft
out=[]
for path in sys.argv[1:]:
 sr,x=wavfile.read(path)
 if x.ndim>1:x=np.mean(x,axis=1)
 x=x.astype(np.float64)
 x=x/(32768.0 if abs(x).max()>3 else 1.)
 f,p=welch(x,fs=sr,window='hann',nperseg=min(len(x),int(sr*2)),
           noverlap=min(len(x),int(sr*2))//2,scaling='density')
 mask=(f>220)&(f<2600)
 inds=np.flatnonzero(mask)
 freq=f[inds]; pw=p[inds]
 ratios=[]
 for i,ff in enumerate(freq):
   floor=pw[(abs(freq-ff)>=55)&(abs(freq-ff)<=170)]
   ratios.append(pw[i]/max(np.median(floor),1e-15))
 peaks,_=find_peaks(10*np.log10(np.maximum(ratios,1e-12)),height=14,
                    distance=max(3,int(25/(f[1]-f[0]))),prominence=8)
 order=sorted(peaks,key=lambda idx:ratios[idx],reverse=True)
 print("FILE",path,"duration",len(x)/sr,"maxamp",max(abs(x)),flush=True)
 for i in order[:8]:
  cf=float(freq[i])
  bkg=np.median(p[(abs(f-cf)>=65)&(abs(f-cf)<=110)])
  sel=(f>=cf-110)&(f<=cf+110)
  nf=f[sel]; excess=np.maximum(p[sel]-bkg,0)
  total=excess.sum()
  def width(frac):
   for half in np.arange(0,110.5,.5):
    s=(nf>=cf-half)&(nf<=cf+half)
    if excess[s].sum()>=frac*total: return 2*half
   return None
  stf,ts,z=stft(x,fs=sr,nperseg=1024,noverlap=896,boundary=None)
  idx=int(np.argmin(abs(stf-cf)))
  env=np.abs(z[idx])**2
  floor=np.quantile(env,.15);pk=np.quantile(env,.95)
  gate=env>(floor+.35*(pk-floor))
  switches=int(np.sum(np.abs(np.diff(gate.astype(np.int8)))))
  rate=round(switches/(len(x)/sr),2)
  item=dict(file=path,carrier_hz=round(cf,2),
            prominence_db=round(float(10*np.log10(ratios[i])),1),
            keyed_transition_rate_per_s=rate,on_fraction=round(float(gate.mean()),2),
            B90_Hz=width(.90),B95_Hz=width(.95),B99_Hz=width(.99))
  print('CANDIDATE',json.dumps(item),flush=True)
  out.append(item)
json.dump(out,open("offair_cw_widths.json","w"),indent=2)

# On NCDXF sample, investigate whether a second nearby spectral peak belongs
# to a different transmission. Analyze each 4 s window separately, with
# timestamps to avoid conflating two callers into the occupied width of one.
path="NCDXF_beacons.ogg.wav"
sr,x=wavfile.read(path)
if x.ndim>1:x=np.mean(x,axis=1)
x=x.astype(np.float64);x/=32768.0 if max(abs(x))>3 else 1.
for start in np.arange(0,17,2):
 y=x[int(start*sr):int((start+4)*sr)]
 f,p=welch(y,fs=sr,nperseg=min(len(y),int(sr*2)),noverlap=int(sr),scaling="density")
 vals=[]
 for cf in (534.0,588.5):
  center=np.max(p[abs(f-cf)<=3.0])
  noise=np.median(p[(abs(f-cf)>95)&(abs(f-cf)<160)])
  sel=abs(f-cf)<=45
  pos=np.maximum(p[sel]-noise,0)
  ff=f[sel]
  def interval(q):
   for half in np.arange(0,45.5,.5):
    if pos[abs(ff-cf)<=half].sum()>=q*pos.sum():return 2*half
  vals.append({"carrier":cf,"strength_db":round(float(10*np.log10(max(center,1e-18))),1),
               "prom_db":round(float(10*np.log10(max(center/max(noise,1e-18),1e-18))),1),
               "B95_near90Hz":interval(.95),"B99_near90Hz":interval(.99)})
 print("TIME_WINDOW",json.dumps({"start_s":int(start),"end_s":int(start+4),"carriers":vals}),flush=True)
