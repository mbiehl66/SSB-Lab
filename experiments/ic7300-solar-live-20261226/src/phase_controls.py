import pathlib
import numpy as np
from scipy import signal
import soundfile as sf
import run_tracking as r,phase_detector as pd,tracking as tr
P=r.P
solar1=signal.resample_poly(r.d.bp(r.audio('solar1.mp4'),48000),1,6)
cases=[('solar1',solar1)]+[('speech_'+sp,x) for sp,uid,ref,x in r.corpus()]
rng=np.random.default_rng(20261226)
cases += [('white_'+str(i),rng.normal(size=80000)) for i in range(10)]
for name,x in cases:
 sc=pd.scans(x,1)
 _,logs=tr.process(x,sc,'fast')
 print(name,'passed',sum(q[2] for q in sc),'/',len(sc),'locks',len(logs))
