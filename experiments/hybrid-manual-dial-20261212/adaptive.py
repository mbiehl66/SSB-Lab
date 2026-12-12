import numpy as np
from psd import estimate

def adaptive(p,variant='adaptive'):
    legacy=estimate(p,kind='baseline')
    hybrid=estimate(p,kind='hybrid',blocks=6,scale=2.5,threshold=2.5)
    if variant=='legacy': return legacy,np.zeros(p.shape[1])
    if variant=='hybrid': return hybrid,np.ones(p.shape[1])
    if variant=='blend': return .5*(legacy+hybrid),np.full(p.shape[1],.5)
    # Broadband level-change indicator, robust to narrowband speech peaks.
    # No clean or noise reference is used.
    fast=p[:,0].astype(float); slow=fast.copy(); state=0.; weights=[]
    for j in range(p.shape[1]):
        x=p[:,j];fast=.94*fast+.06*x;slow=.996*slow+.004*x
        ratio=10*np.log10(np.maximum(fast[10:98],1e-11)/np.maximum(slow[10:98],1e-11))
        qlo,qhi=np.quantile(ratio,[.25,.75]); change=max(qlo,-qhi,0.)
        target=np.clip((change-0.75)/2.25,0,1)
        state += (.12 if target>state else .012)*(target-state)
        weights.append(state)
    w=np.array(weights,dtype=p.dtype)
    return legacy*(1-w)+hybrid*w,w
