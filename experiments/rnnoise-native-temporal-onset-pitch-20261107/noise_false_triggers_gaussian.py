"""Noise-only attack false-trigger and attenuation diagnostic for causal RN gain hook."""
import sys,ctypes,json
from pathlib import Path
import numpy as np
from scipy.signal import sosfilt
sys.path.insert(0,'/mnt/data/rnnoise_threeway')
sys.path.insert(0,'/mnt/data/rn_rnd')
from native_gain_experiment import solar_noise,prepare_input,load_dataset
from paired_baseline import BAND_SOS
from rn_variants import get_onsets
from native_core import native_stock
from temporal_v2.run_causal import Ctl,CONFIGS
ctl=Ctl()
[(meta,clean)]=load_dataset([2035],Path('/mnt/data/rn_rnd/temporal_v1/development/audio_cache'))
solar=solar_noise()
rows=[]
for noise in ['gaussian']:
 for snr in [-10,-5,0,5]:
  rng=np.random.default_rng(20261108+2035*53+snr*109+(0 if noise=='gaussian' else 123))
  mixed=prepare_input(clean,noise,snr,rng,solar)
  pure_noise=(mixed-sosfilt(BAND_SOS,clean).astype('float32'))[:8000*25]
  ctl.set(CONFIGS[0],None);stock,vad=native_stock(pure_noise)
  onsets=get_onsets(pure_noise,vad)
  cf=[x for x in CONFIGS if x[0]=='gate025_sm80_pitch05'][0]
  ctl.set(cf,onsets);cleaned,_=native_stock(pure_noise)
  rm=lambda x:float(np.sqrt(np.mean(x.astype('float64')**2)))
  sec=len(pure_noise)/8000
  r=dict(noise=noise,snr_db=snr,seconds=sec,false_triggers=len(onsets),false_triggers_per_min=len(onsets)*60/sec,stock_atten_db=20*np.log10(rm(pure_noise)/max(rm(stock),1e-12)),variant_atten_db=20*np.log10(rm(pure_noise)/max(rm(cleaned),1e-12)),stats=ctl.stats())
  print(r,flush=True);rows.append(r)
Path('/mnt/data/rn_rnd/temporal_v2/noise_only_gaussian.json').write_text(json.dumps(rows,indent=2))