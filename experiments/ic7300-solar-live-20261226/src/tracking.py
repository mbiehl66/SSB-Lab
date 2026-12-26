"""8 kHz causal solar comb tracking candidates. Experimental only."""
import numpy as np
from scipy import signal
from numba import njit
import solar_detector as sd

N=4096
H=800
FS=8000
FADE=1200

def delta(a,b):
    return (a-b+30)%60-30

def scans(x):
    return [(end,*sd.detect(x[end-N:end],N)[:4])
            for end in range(N,len(x)+1,H)]

def sos_for(teeth):
    return np.array([np.r_[*signal.iirnotch(float(f),float(f)/8,FS)]
                     for f in teeth if 100<float(f)<3900]).reshape(-1,6)

@njit(cache=True)
def partial_block(x, coeff, zi, wet, target):
    out=np.empty_like(x)
    step=1.0/(FS*.3)
    for t in range(len(x)):
        y=x[t]
        for k in range(len(wet)):
            wet[k]+= min(step,max(-step,target[k]-wet[k]))
            z=coeff[k,0]*y+zi[k,0]
            zi[k,0]=coeff[k,1]*y-coeff[k,4]*z+zi[k,1]
            zi[k,1]=coeff[k,2]*y-coeff[k,5]*z
            y+=(z-y)*wet[k]
        out[t]=y
    return out

def process(x,scan,mode,events=()):
    """Modes fixed, reacquire, track, tune_reset. All start with the same lock rule."""
    y=x.copy()
    base=None; offset=None; sos=None; zi=None; start=None
    wet=None; misses=None
    old_sos=old_zi=None
    streak=0; prev=None; candidate=0; candprev=None; last_event=-1
    logs=[]; events=tuple(events)
    for idx,(end,off,ok,score,teeth) in enumerate(scan):
        nextend=min(end+H,len(x))
        if mode=='tune_reset' and any(last_event<e<=end for e in events):
            last_event=max(e for e in events if e<=end)
            base=offset=sos=zi=start=None
            streak=candidate=0;prev=candprev=None
            logs.append((end/FS,'reset',None))
        if mode=='tune_reset' and last_event>=0 and end-N<last_event:
            continue
        if base is None:
            streak=(streak+1 if prev is not None and abs(delta(off,prev))<=1 else 1) if ok else 0
            prev=off if ok else None
            if streak>=3:
                base=np.asarray(teeth[:60],dtype=float).copy()
                offset=off
                sos=sos_for(base);zi=np.zeros((len(sos),2))
                wet=np.ones(len(sos));misses=np.zeros(len(sos),dtype=np.int64)
                start=end;candidate=0;candprev=None
                logs.append((end/FS,'lock',float(offset)))
        elif mode!='fixed':
            if ok and abs(delta(off,offset))>1.5:
                candidate=(candidate+1 if candprev is not None and abs(delta(off,candprev))<=1 else 1)
                candprev=off
            else:
                candidate=0;candprev=None
            if candidate>=(2 if mode in ('fast','fast_fade') else 3):
                if mode=='fast_fade' and sos is not None:
                    old_sos=sos.copy();old_zi=zi.copy()
                base=np.asarray(teeth[:60],dtype=float).copy()
                offset=off;sos=sos_for(base);zi=np.zeros((len(sos),2))
                wet=np.ones(len(sos));misses=np.zeros(len(sos),dtype=np.int64)
                start=end;candidate=0;candprev=None
                logs.append((end/FS,'relock',float(offset)))
            elif mode in ('track','track_release','fast','fast_fade') and ok and abs(delta(off,offset))<=1.5:
                step=float(np.clip(delta(off,offset),-.5,.5))
                if abs(step)>1e-9:
                    base=base+step;offset=(offset+step)%60
                    newsos=sos_for(base)
                    if newsos.shape==sos.shape:sos=newsos
        if sos is not None and len(sos) and nextend>end:
            if mode=='track_release':
                supported=np.array([np.any(np.abs(teeth-f)<=2) for f in base])
                misses=np.where(supported,0,misses+1)
                target=(misses<8).astype(float)
                z=partial_block(x[end:nextend],sos,zi,wet,target)
            else:
                z,zi=signal.sosfilt(sos,x[end:nextend],zi=zi)
            fade=np.minimum(1,(np.arange(end,nextend)-start)/FADE)
            y[end:nextend]=x[end:nextend]+fade*(z-x[end:nextend])
            if mode=='fast_fade' and old_sos is not None:
                oz,old_zi=signal.sosfilt(old_sos,x[end:nextend],zi=old_zi)
                y[end:nextend]+=(1-fade)*(oz-x[end:nextend])
                if nextend>=start+FADE:old_sos=old_zi=None
    return y,logs
