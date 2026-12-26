import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import pathlib,glob,csv,json
import numpy as np,soundfile as sf
from scipy import signal
import tracking as tr,solar_detector as sd,dsp as d
P=pathlib.Path(__file__).resolve().parent.parent.parent
file=next((P/'live7300').glob('*.wav'))
x,fs=sf.read(file);x=signal.resample_poly(x,8000,fs);x=signal.sosfilt(signal.butter(4,[250,2950],fs=8000,btype='bandpass',output='sos'),x)
scan=tr.scans(x)
out=P/'live7300/results';out.mkdir(exist_ok=True)
with (out/'scans.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['time_s','offset_hz','passed','score','teeth'])
 for end,off,ok,score,teeth in scan:w.writerow([end/8000,off,ok,score,len(teeth)])
for mode in ['fixed','reacquire','track','track_release','fast']:
 y,logs=tr.process(x,scan,mode)
 np.save(out/(mode+'.npy'),y.astype('float32'))
 (out/(mode+'_events.json')).write_text(json.dumps(logs,indent=2))
 print(mode,'events',logs,'overall attenuation',round(20*np.log10(np.sqrt(np.mean(x*x))/np.sqrt(np.mean(y*y))),2))
runs=[];cur=[]
for end,off,ok,score,teeth in scan:
 if ok and (not cur or abs(tr.delta(off,cur[-1][1]))<=1):
  cur.append((end/8000,off,score))
 else:
  if cur:runs.append(cur)
  cur=[(end/8000,off,score)] if ok else []
if cur:runs.append(cur)
print('stable runs >= .3s')
for a in runs:
 if len(a)>=3:print(round(a[0][0],2),round(a[-1][0],2),'offset',round(float(np.median([v[1] for v in a])),2),'n',len(a))
print('passed',sum(bool(q[2]) for q in scan),'/',len(scan))
