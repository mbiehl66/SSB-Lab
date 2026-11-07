"""Produce exact paired aligned examples, no output-level normalization."""
from pathlib import Path
import numpy as np,soundfile as sf,sys
sys.path.insert(0,'/mnt/data/rn_rnd');sys.path.insert(0,'/mnt/data/rnnoise_threeway');sys.path.insert(0,'/mnt/data/rn_train_20261107')
from native_gain_experiment import load_dataset,solar_noise,prepare_input,dpdf_process,DPDF_MODEL
from evaluate_native import NativeRNNoise
R=Path('/mnt/data/rn_train_20261107');O=R/'listening';O.mkdir(exist_ok=True)
new=NativeRNNoise(R/'native_final/librnnoise_ssb.so')
stock=NativeRNNoise('/mnt/data/rnnoise_threeway/native/librnnoise.so')
solar=solar_noise()
for meta,clean in load_dataset([2277,7976],Path('/mnt/data/rn_rnd/temporal_v1/development/audio_cache')):
 sid=int(meta['speaker_id'])
 for typ,snr in [('gaussian',-5),('solar',0)]:
  rng=np.random.default_rng(20261108+sid*53+snr*109+(0 if typ=='gaussian' else 123))
  x=prepare_input(clean,typ,snr,rng,solar)
  aud={'raw':x,'rn-stock':stock.process(x),'rn-trained':new.process(x),'dpdfnet2':dpdf_process(x,DPDF_MODEL)}
  for eng,w in aud.items():
   sf.write(O/f'{sid}_{typ}_{snr:+d}_{eng}.flac',w,8000,subtype='PCM_16')
  print(sid,typ,snr,'seconds',len(x)/8000,flush=True)
(O/'README.txt').write_text('Paired audio, equal input gains, no loudness matching or post processing. Same 8 kHz SSB mixture, stock RNNoise, newly trained RNNoise, and DPDFNet-2. Gaussian -5 dB and recorded solar noise 0 dB. Original clip durations 47.5s and 50.9s.')