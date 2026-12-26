import numpy as np
from scipy import signal
import run_tracking as r,tracking as t,solar_detector as sd
x=signal.resample_poly(r.d.bp(r.audio('solar2.mp4'),48000),1,6)
x=np.tile(x,3)
scan=t.scans(x)
y,logs=t.process(x,scan,'fixed')
tm,typ,off=logs[0];end=round(tm*t.FS)
entry=next(e for e in scan if e[0]==end)
z=x.copy();v=sd.bank(x[end:],entry[4][:60])
fade=np.minimum(1,np.arange(len(v))/t.FADE)
z[end:]+=fade*(v-x[end:])
err=np.max(abs(y-z))
assert err<1e-8,(err,logs)
print('fixed vs original bank max error',err)
for name,xx in [('solar1',signal.resample_poly(r.d.bp(r.audio('solar1.mp4'),48000),1,6)),('speech',r.corpus()[0][3])]:
 ss=t.scans(xx)
 for mode in ['fixed','track','fast','track_release']:
  yy,log=t.process(xx,ss,mode)
  assert np.isfinite(yy).all()
  print(name,mode,'locks',len(log),'max change',float(np.max(abs(yy-xx))))
