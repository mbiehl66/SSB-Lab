import os,json,csv,sys,time
from pathlib import Path
import numpy as np
from scipy import signal as sig,ndimage
from eval_lib import *
from broadband_chain import run_chain, _noise_estimate
P=Path(__file__).parent

def atten(a,b):return float(10*np.log10((np.mean(a*a)+1e-20)/(np.mean(b*b)+1e-20)))
def filt(s,n,kind,strength=1.,fft=512):
 x=s+n;hop=fft//4
 def st(a):return sig.stft(a,fs=FS,window='hann',nperseg=fft,noverlap=fft-hop,boundary='zeros',padded=True)[2]
 z=st(x);bins,frames=z.shape;psd=np.zeros(bins);smooth=np.zeros(bins);smgain=np.ones(bins);G=np.ones_like(z.real)
 for j in range(frames):
  pow=np.abs(z[:,j])**2+1e-11;_noise_estimate(pow,psd,smooth,j>0)
  if kind=='mask':
   energy=ndimage.uniform_filter1d(pow,size=5,mode='nearest');ratio=10*np.log10(np.maximum(energy,1e-11)/np.maximum(psd,1e-11));p=1/(1+np.exp(-np.clip((ratio-2)/2.2,-30,30)));g=1-strength*(1-np.maximum(10**(-25*strength/20),p));a=.45
  elif kind=='spec':
   g=np.maximum(10**(-30*strength/20),np.sqrt(np.maximum(0,1-5*strength**1.5*psd/np.maximum(smooth,1e-11))));a=.25
  elif kind=='soft':
   # Smooth local evidence in both numerator and denominator; less biased estimate near passband edges.
   en=ndimage.uniform_filter1d(pow,size=3,mode='nearest');dn=ndimage.uniform_filter1d(psd,size=3,mode='nearest');ratio=10*np.log10(np.maximum(en,1e-11)/np.maximum(dn,1e-11));p=1/(1+np.exp(-np.clip((ratio-4)/2.0,-30,30)));g=np.maximum(.10,p**strength);a=.6
  else:raise ValueError(kind)
  smgain=(1-a)*smgain+a*g;G[:,j]=smgain
 def ap(a):return sig.istft(st(a)*G,fs=FS,window='hann',nperseg=fft,noverlap=fft-hop,boundary=True)[1][:len(a)].astype(np.float32)
 return ap(s),ap(n)
configs=[('mask',.85,1024),('mask',1.,1024),('mask',1.,512),('mask',1.,256),('spec',.45,1024),('spec',.55,1024),('spec',.65,1024),('soft',1.,512),('soft',1.5,512),('soft',1.,256),('soft',1.5,256)]
def name(c):return f'{c[0]}-{c[1]}-N{c[2]}'
def main():
 cases=build_cases('/mnt/data','dev',4);rows=[]
 for c in cases:
  for snr in [-5,0,5]:
   s,n=mixture(c,snr);o=c['offset']
   for config in configs:
    a,b=filt(s,n,*config);rows.append(dict(case=c['id'],snr=snr,method=name(config),noise_att_db=atten(n[o:],b[o:]),speech_att_db=atten(s[o:],a[o:])) )
 with (P/'acoustic_dev.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
 results=[]
 for c in configs:
  rr=[r for r in rows if r['method']==name(c)];na=np.mean([r['noise_att_db'] for r in rr]);sa=np.mean([r['speech_att_db'] for r in rr]);results.append((name(c),round(na,3),round(sa,3),round(na-sa,3)))
 print(results,flush=True)
if __name__=='__main__':main()
