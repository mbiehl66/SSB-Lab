#!/usr/bin/env python3
"""Matched 60-second listening clips (native amplitudes, no normalization)."""
import csv,io,zipfile
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from paired_baseline import SAMPLE_IDS,ARCHIVE,DPDF_MODEL,load_source,solar_noise,prepare_input,dpdf_process
from rn_variants import process_three

D=Path(__file__).resolve().parent
out=D/'previews';out.mkdir(exist_ok=True)
info=[]
with zipfile.ZipFile(ARCHIVE) as z:
 m=list(csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/manifest.csv').decode())))
 cid=SAMPLE_IDS[0];row,clean=load_source(z,m,cid)
 for noise,snr in [('gaussian',-5),('solar',0)]:
  seed=20261106+int(cid.split('_')[1])*53+int(snr)*109+(0 if noise=='gaussian' else 123)
  x=prepare_input(clean,noise,snr,np.random.default_rng(seed),solar_noise() if noise=='solar' else None)
  tracks={'raw':x,'dpdfnet2':dpdf_process(x,DPDF_MODEL),**process_three(x)[0]}
  beginning=round(float(row['eval_start_s'])*8000); end=beginning+60*8000
  assert end<=len(x)
  for name,y in tracks.items():
   clip=resample_poly(y[beginning:end],2,1).astype(np.float32)
   fn=f'{noise}_{snr:+d}db_{name}_60s.wav'
   assert max(abs(clip))<1, (fn,max(abs(clip)))
   sf.write(out/fn,clip,16000,subtype='PCM_16')
   info.append((fn,float(np.sqrt(np.mean(clip*clip))),float(np.max(np.abs(clip)))))
   print(fn,info[-1][1:],flush=True)
(out/'README.txt').write_text('SSB Lab paired 60 second listening samples (2026-11-07).\n'
    'The same 60 s target excerpt from speaker 260, at the two noises indicated.\n'
    'Input 300-3100 Hz bandpass applied once; no conventional noise reduction.\n'
    'Native output amplitude preserved, NO level matching / AGC applied.\n'
    'The WAVs are 16 kHz PCM for convenient listening; all model inference at 8/48 kHz as appropriate.\n'
    'These previews DO NOT replace transcript-based ASR WER; listen for clipped initials and watery consonants.\n')
with zipfile.ZipFile(D/'RNNoise_DPDF_60s_listening.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=4) as zz:
 for p in out.iterdir():zz.write(p,arcname=p.name)
print('Archive',D/'RNNoise_DPDF_60s_listening.zip')