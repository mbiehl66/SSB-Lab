import numpy as np
from optimize import apply, atten, BASE, stft
# Causal subwindow minima, inspired by Martin/MCRA, not exact implementations.
def estimate(p,kind='baseline',blocks=6,scale=1.8,threshold=2.5):
    if kind=='baseline':
        from broadband_chain import _noise_estimate
        n=np.zeros(p.shape[0]);sm=n.copy();out=np.empty_like(p)
        for j in range(p.shape[1]):
            _noise_estimate(p[:,j],n,sm,j>0);out[:,j]=n
        return out
    sm=p[:,0].astype(float); n=sm.copy(); mn=sm.copy(); ring=np.full((blocks,len(sm)),np.inf); ptr=0
    out=np.empty_like(p); prob=np.zeros_like(sm)
    for j in range(p.shape[1]):
        x=p[:,j]; sm=.85*sm+.15*x; mn=np.minimum(mn,sm)
        m=np.maximum(np.minimum(mn,ring.min(axis=0)),1e-11)
        if kind=='min':
            target=scale*m; n=.9*n+.1*target
        elif kind in ('mcra','hybrid'):
            prob=.8*prob+.2*(sm/m>threshold)
            a=.08*(1-prob)+.0008*prob
            n=n+a*(x-n)
            if kind=='hybrid': n=np.minimum(n,scale*m)
        else: raise ValueError(kind)
        out[:,j]=np.maximum(n*(scale if kind=='mcra' else 1),1e-11)
        if (j+1)%25==0:
            ring[ptr]=mn;ptr=(ptr+1)%blocks;mn=sm.copy()
    return out
CONFIGS={'legacy':dict(kind='baseline')}
for b in [3,6,12]:
    for sc in [1.5,2.0,2.5]: CONFIGS[f'min_{b}_{sc}']=dict(kind='min',blocks=b,scale=sc)
for b in [3,6]:
    for th in [2.,3.]: CONFIGS[f'mcra_{b}_{th}']=dict(kind='mcra',blocks=b,scale=1.,threshold=th)
for b in [3,6]:
    for sc in [2.,2.5]: CONFIGS[f'hybrid_{b}_{sc}']=dict(kind='hybrid',blocks=b,scale=sc,threshold=2.5)
def features(s,n):
    zs,zn=stft(s,256),stft(n,256); p=np.abs(stft(s+n,256))**2+1e-11
    return zs,zn,p
def psd_error(ds,zn,o):
    k=o//64; sl=slice(10,98)
    truth=np.mean(np.abs(zn[sl,k:])**2,axis=1,keepdims=True)
    err=10*np.log10(np.maximum(ds[sl,k:],1e-11)/np.maximum(truth,1e-11))
    return float(np.mean(err)),float(np.mean(np.abs(err)))
