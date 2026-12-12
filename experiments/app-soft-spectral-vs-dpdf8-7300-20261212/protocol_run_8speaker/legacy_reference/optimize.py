import os, json, csv, time, hashlib
from pathlib import Path
import numpy as np, scipy, soundfile as sf
from scipy import signal as sig, ndimage
from eval_lib import *
from broadband_chain import _noise_estimate
P=Path(__file__).parent
# One-factor screen around the previously selected mask. Fixed time-varying gain smoothing.
BASE=dict(fft=256,mid=4.,slope=2.,freq=3,attack=.6,release=.6,power=1.5,floor=.1)
CONFIGS={'strong':BASE.copy()}
for k,vs in {'fft':[128,512],'mid':[3.,5.],'slope':[1.5,2.5],'freq':[1,5],'attack':[.9], 'release':[.2,.85], 'power':[.5,1.,2.], 'floor':[.2,.05]}.items():
 for v in vs: CONFIGS[f'{k}-{v}']={**BASE,k:v}

def stft(a,N):return sig.stft(a,fs=FS,window='hann',nperseg=N,noverlap=N-N//4,boundary='zeros',padded=True)[2]
def atten(x,y):return float(10*np.log10((np.mean(x*x)+1e-20)/(np.mean(y*y)+1e-20)))
def analyze(s,n,N):
 zs,zn=stft(s,N),stft(n,N);z=stft(s+n,N);p=np.abs(z)**2+1e-11; psd=np.zeros(p.shape[0]);smooth=psd.copy();ds=np.empty_like(p)
 for j in range(p.shape[1]):
  _noise_estimate(p[:,j],psd,smooth,j>0);ds[:,j]=psd
 return zs,zn,p,ds

def apply(s,n,c,anal=None):
 N=c['fft'];zs,zn,p,ds=analyze(s,n,N) if anal is None else anal
 en=ndimage.uniform_filter1d(p,size=c['freq'],axis=0,mode='nearest'); dn=ndimage.uniform_filter1d(ds,size=c['freq'],axis=0,mode='nearest'); ratio=10*np.log10(np.maximum(en,1e-11)/np.maximum(dn,1e-11)); g=np.maximum(c['floor'],(1/(1+np.exp(-np.clip((ratio-c['mid'])/c['slope'],-30,30))))**c['power'])
 cur=np.ones(p.shape[0],dtype=g.dtype);G=np.empty_like(g)
 for j in range(g.shape[1]):
  a=np.where(g[:,j]>cur,c['attack'],c['release']);cur=(1-a)*cur+a*g[:,j];G[:,j]=cur
 def inv(z):return sig.istft(z*G,fs=FS,window='hann',nperseg=N,noverlap=N-N//4,boundary=True)[1][:len(s)].astype(np.float32)
 return inv(zs),inv(zn)

def writecsv(name,rows):
 with (P/name).open('w') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def cases_manifest(cs):return [{k:v for k,v in c.items() if k!='clean'} for c in cs]
def screen():
 cs=build_cases('/mnt/data','dev',8)[4:];rows=[];t=time.time()
 for c in cs:
  o=c['offset']
  for snr in SNR_LIST:
   s,n=mixture(c,snr,1);a={N:analyze(s,n,N) for N in [128,256,512]}
   for k,p in CONFIGS.items():
    ps,pn=apply(s,n,p,a[p['fft']]);rows.append(dict(case=c['id'],speaker=c['speaker'],snr=snr,seed=1,method=k,noise_att_db=atten(n[o:],pn[o:]),speech_att_db=atten(s[o:],ps[o:])))
   writecsv('screen.csv',rows)
  print('screen',c['speaker'],len(rows),round(time.time()-t,1),flush=True)
 agg=[]
 for k in CONFIGS:
  for snr in SNR_LIST:
   r=[x for x in rows if x['method']==k and x['snr']==snr];agg.append(dict(method=k,snr=snr,noise=float(np.mean([x['noise_att_db'] for x in r])),speech=float(np.mean([x['speech_att_db'] for x in r]))))
 writecsv('screen_summary.csv',agg)
 overall=[]
 for k in CONFIGS:
  r=[x for x in agg if x['method']==k];overall.append(dict(method=k,noise=float(np.mean([x['noise'] for x in r])),speech=float(np.mean([x['speech'] for x in r]))))
 writecsv('screen_overall.csv',overall)
 # Minimum speech attenuation among configurations meeting 8-10 dB mean target, then prefer greater noise reduction for ties.
 candidates=[x for x in overall if 8<=x['noise']<=10];best=min(candidates,key=lambda x:(x['speech'],-x['noise'])) if candidates else min(overall,key=lambda x:abs(x['noise']-9))
 # Oracle-labelled calibration, not an automatic SNR estimator; targets are explicitly engineering choices.
 targets={15:3,10:5,5:8,0:9,-5:10,-10:10}
 profile={}
 for snr,target in targets.items():
  rr=[x for x in agg if x['snr']==snr];eligible=[x for x in rr if target<=x['noise']<=target+2];best_s=min(eligible,key=lambda x:x['speech']) if eligible else min(rr,key=lambda x:abs(x['noise']-target));profile[snr]=best_s['method']
 sel=dict(fixed=best['method'],profile=profile,targets=targets,configurations=CONFIGS,dev_cases=cases_manifest(cs),dev_seed=1)
 (P/'selection.json').write_text(json.dumps(sel,indent=2)); print('SELECTED',best,profile,flush=True)

if __name__=='__main__':screen()
