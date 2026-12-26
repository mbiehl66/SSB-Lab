import pathlib,json
import numpy as np,soundfile as sf
from scipy import signal
import phase_detector as pd,tracking as tr
P=pathlib.Path(__file__).resolve().parent.parent.parent
x,fs=sf.read(next((P/'live7300').glob('*.wav')))
x=signal.resample_poly(x,8000,fs)
x=signal.sosfilt(signal.butter(4,[250,2950],fs=8000,btype='bandpass',output='sos'),x)
sc=pd.scans(x,1);hp=signal.butter(6,3300,fs=8000,btype='highpass',output='sos')
rows=[]
for mode in ['fast','fast_fade']:
 y,logs=tr.process(x,sc,mode)
 h=signal.sosfilt(hp,y)
 for sec,kind,off in logs:
  if kind!='relock':continue
  i=round(sec*8000);seg=h[i-80:i+1200]
  rows.append(dict(mode=mode,time_s=sec,high_band_rms=float(np.sqrt(np.mean(seg**2))),high_band_peak=float(np.max(abs(seg)))))
out=P/'live7300/results/transition.csv'
import csv
with out.open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
print(rows)
