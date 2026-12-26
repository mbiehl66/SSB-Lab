"""Exploratory channel and harmonic-grid diagnostics for the supplied MP4s."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[k]='1'
import csv, pathlib, subprocess
import numpy as np
from scipy import signal, ndimage
from validate_two import ROOT,SOURCES
rows=[]
for source,fn in [('solar1a','12-Solar-noise-1a.mp4'),('solar2a','15-Solar-noise-2a.mp4')]:
    raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(SOURCES/fn),'-f','f32le','-ac','2','-ar','8000','pipe:1'])
    x=np.frombuffer(raw,dtype='<f4').reshape(-1,2).astype(float)
    corr=np.corrcoef(x.T)[0,1]
    for channel,y in [('left',x[:,0]),('right',x[:,1]),('mono',x.mean(axis=1))]:
        y=signal.sosfilt(signal.butter(4,[250,2950],fs=8000,btype='bandpass',output='sos'),y)
        f,p=signal.welch(y,fs=8000,nperseg=4096,noverlap=2048)
        floor=ndimage.median_filter(p,size=21,mode='nearest')
        db=10*np.log10((p+1e-20)/(floor+1e-20))
        for spacing in [50,60]:
            scores=[]
            for offset in np.arange(0,spacing,.5):
                teeth=np.arange(offset+spacing*int(np.ceil((300-offset)/spacing)),2700,spacing)
                scores.append(np.mean(np.clip(np.interp(teeth,f,db),0,15)))
            j=int(np.argmax(scores))
            rows.append(dict(source=source,channel=channel,stereo_correlation=corr,
                rms=float(np.sqrt(np.mean(y*y))),spacing_hz=spacing,
                best_offset_hz=j*.5,mean_clipped_prominence_db=max(scores)))
with (ROOT/'results/spectrum.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
for r in rows: print(r)
