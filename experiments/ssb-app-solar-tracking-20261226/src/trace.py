"""Detailed notch-frequency trace for one 0 dB speaker per recording."""
import os
os.environ['SOLAR_TRACE']='1'
import bench as b
import csv,json,pathlib,struct,subprocess
import numpy as np
from scipy import signal
sp,uid,ref,clean=b.corpus()[0]
noise=b.noises();out=[]
for source in ['solar1a','solar2a']:
 for condition in ['steady','jumps','drift']:
  lead=3*b.FS;tail=b.FS;n=lead+len(clean)+tail
  if source=='solar2a':z=b.loop(noise[source],n,0)
  else:z=noise[source][:n].copy()
  t=np.arange(n)/b.FS
  if condition!='steady':
   shifts=np.where(t<7,0,np.where(t<11,8,-11)) if condition=='jumps' else 2*np.sin(2*np.pi*t/8)
   z=np.real(signal.hilbert(z)*np.exp(2j*np.pi*np.cumsum(shifts)/b.FS))
  sl=slice(lead,lead+len(clean))
  z*=b.rms(clean)/b.rms(b.bp(z)[sl])
  x=np.pad(clean,(lead,tail))+z;x*=min(1,.95/np.max(abs(x)))
  x=np.pad(x,(0,(-len(x))%128)).astype('<f4')
  p=subprocess.run(['node',str(b.ROOT/'src/render.cjs')],input=struct.pack('<I',len(x))+x.tobytes(),capture_output=True,check=True)
  size=struct.unpack_from('<I',p.stdout)[0];meta=json.loads(p.stdout[4:4+size])
  for q in meta['trace']:
   f=np.array(q.pop('notches'))
   out.append(dict(source=source,condition=condition,speaker=sp,**q,
       notch_count=len(f),notch_hz=json.dumps(f.tolist(),separators=(',',':'))))
with (b.ROOT/'results/trace.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(out[0]));w.writeheader();w.writerows(out)
print('Trace rows',len(out))
