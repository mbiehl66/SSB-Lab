import pathlib,json,csv,glob
import numpy as np,soundfile as sf
from scipy import signal,ndimage
import phase_detector as pd,tracking as tr
P=pathlib.Path(__file__).resolve().parent.parent.parent
x,fs=sf.read(next((P/'live7300').glob('*.wav')))
x=signal.resample_poly(x,8000,fs)
x=signal.sosfilt(signal.butter(4,[250,2950],fs=8000,btype='bandpass',output='sos'),x)
out=P/'live7300/results'
ys={'input':x}
for nf in [1,2]:
 scan=pd.scans(x,nf)
 for mode in ['fixed','fast']:
  y,logs=tr.process(x,scan,mode)
  key=f'phase{nf}_{mode}';ys[key]=y
  (out/(key+'_events.json')).write_text(json.dumps(logs,indent=2))
 print('families',nf,'passed',sum(q[2] for q in scan),'/',len(scan))
 with (out/f'phase{nf}_scans.csv').open('w',newline='') as f:
  w=csv.writer(f);w.writerow(['time','phase','passed','score','teeth'])
  for end,off,ok,score,teeth in scan:w.writerow([end/8000,off,ok,score,len(teeth)])
# Evaluate against peaks selected on input only in disjoint 1 s windows.
# Use the two best phase estimates on each window and measure line energy in all outputs.
rows=[]
for i in range(1,len(x)//8000):
 seg=x[i*8000:(i+1)*8000]
 off,ok,score,teeth=pd.detect(seg[-4096:],2)
 if not ok:continue
 f=np.fft.rfftfreq(8192,1/8000)
 pin=abs(np.fft.rfft(seg*signal.windows.hann(8000),8192))**2
 floor=ndimage.median_filter(pin,size=31)
 ix=np.unique(np.concatenate([np.flatnonzero(abs(f-t)<=2.5) for t in teeth]))
 bg=np.maximum(pin[ix]-floor[ix],0)
 den=bg.sum()
 if den<=0:continue
 for name,y in ys.items():
  p=abs(np.fft.rfft(y[i*8000:(i+1)*8000]*signal.windows.hann(8000),8192))**2
  fo=ndimage.median_filter(p,size=31)
  residual=np.maximum(p[ix]-fo[ix],0).sum()
  offmask=(f>=300)&(f<=2700)
  for t in teeth:offmask&=abs(f-t)>12
  offdelta=10*np.log10((pin[offmask].sum()+1e-20)/(p[offmask].sum()+1e-20))
  rows.append(dict(second=i,method=name,line_atten_db=10*np.log10((den+1e-20)/(residual+1e-20)),off_line_atten_db=offdelta,phase=off,score=score))
with (out/'line_metrics.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
for name in ys:
 r=[v for v in rows if v['method']==name]
 print(name,'seconds',len(r),'median line attenuation',round(float(np.median([v['line_atten_db'] for v in r])),2),'median off-line',round(float(np.median([v['off_line_atten_db'] for v in r])),2))
