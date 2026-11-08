import sys,json
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly,sosfilt
sys.path.insert(0,str(Path(__file__).parent/'previous/baseline'));import benchmark as base
from run_wdsp import process
out=[]
rng=np.random.default_rng(20261107)
z=sosfilt(base.BAND_SOS,rng.standard_normal(8*8000)).astype(np.float64)
z=z/np.std(z)
for level in [0.005,0.025,0.100]:
 x=z*level
 for s in [0,1]:
  y16,d=process(resample_poly(x,2,1),slot=s)
  y=resample_poly(y16,1,2)[:len(x)]
  a=x[2*8000:];b=y[2*8000:]
  red=20*np.log10((np.sqrt(np.mean(a*a))+1.e-12)/(np.sqrt(np.mean(b*b))+1.e-12))
  row=dict(rms_in=level,model=['standard','premium'][s],noise_reduction_db=round(float(red),2),delay_samples_16k=d)
  out.append(row);print(row,flush=True)
Path('/mnt/data/wdsp_eval/noise_only.json').write_text(json.dumps(out,indent=2))