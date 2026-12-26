"""Experimental independent solar comb phases, causal 8 kHz analysis."""
import numpy as np
from scipy import signal,ndimage
FS=8000
N=4096
H=800
GRID=np.arange(0,60,.5)
K=np.arange(5,46)
T=GRID[:,None]+60*K[None,:]
V=(T>=300)&(T<=2700)
WIN=signal.windows.blackman(N)
F=np.fft.rfftfreq(N,1/FS)
def distance(a,b):return abs((a-b+30)%60-30)
def detect(x,maxfamilies=2):
 p=abs(np.fft.rfft(x*WIN))**2
 floor=ndimage.median_filter(p,size=21,mode='nearest')
 db=10*np.log10((p+1e-20)/(floor+1e-20))
 d=np.where(V,np.interp(T,F,db),0)
 score=(np.clip(d,0,15)*V).sum(1)/V.sum(1)
 support=((d>=7)&V).sum(1)/V.sum(1)
 bands=np.stack([((d>=7)&V&(T>=lo)&(T<lo+480)).any(1) for lo in range(300,2700,480)]).sum(0)
 eligible=(score>=7)&(support>=.5)&(bands>=4)
 choices=[]
 for j in np.argsort(-score):
  if not eligible[j]:continue
  if any(distance(GRID[j],GRID[i])<8 for i in choices):continue
  choices.append(j)
  if len(choices)==maxfamilies:break
 if not choices:return 0.,False,float(score.max()),np.array([])
 freq=np.concatenate([T[j][V[j]& (d[j]>=7)] for j in choices])
 prom=np.concatenate([d[j][V[j]& (d[j]>=7)] for j in choices])
 freq=freq[np.argsort(-prom)[:60]]
 return float(GRID[choices[0]]),True,float(score[choices[0]]),freq
def scans(x,maxfamilies=2):
 return [(end,*detect(x[end-N:end],maxfamilies)) for end in range(N,len(x)+1,H)]
