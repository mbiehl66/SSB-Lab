#!/usr/bin/env python3
"""Produce matched 60s waveform previews, without per-condition normalization."""
from pathlib import Path
import sys,zipfile,csv,io,json
import numpy as np,soundfile as sf
sys.path.insert(0,'/mnt/data/rnnoise_threeway')
from paired_baseline import ARCHIVE,SAMPLE_IDS,load_source,solar_noise,prepare_input,dpdf_process,DPDF_MODEL
from rn_variants import get_onsets
from native_core import native_stock
from run_causal import Ctl,CONFIGS
HERE=Path(__file__).resolve().parent;output=HERE/'listening';output.mkdir(parents=True,exist_ok=True)
solar=solar_noise();ctl=Ctl()
with zipfile.ZipFile(ARCHIVE) as z:
 mani=list(csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/manifest.csv').decode())))
 cid=SAMPLE_IDS[0];meta,clean=load_source(z,mani,cid)
 cases=[('gaussian_m5','gaussian',-5),('solar_0','solar',0)]
 for prefix,noise,snr in cases:
  if len(list(output.glob(prefix+'__*.wav')))==6:
   print(prefix,'already complete; skipping',flush=True)
   continue
  seed=20261106+int(cid.split('_')[1])*53+snr*109+(0 if noise=='gaussian' else 123)
  original=prepare_input(clean,noise,snr,np.random.default_rng(seed),solar)[:60*8000]
  ctl.set(CONFIGS[0],None);stock,vad=native_stock(original)
  schedule=get_onsets(original,vad)
  tracks={'raw':original,'dpdfnet2':dpdf_process(original,DPDF_MODEL),'rn_stock':stock}
  for key,conf in [('rn_smoothing080','smo80'),('rn_pitch050','pitch05'),('rn_onset_smoothing_pitch050','gate025_sm80_pitch05')]:
   c=next(t for t in CONFIGS if t[0]==conf)
   ctl.set(c,schedule if 'gate' in conf else None)
   track,_=native_stock(original)
   tracks[key]=track
  for name,a in tracks.items():
   sf.write(output/(prefix+'__'+name+'.wav'),a,8000,subtype='PCM_16')
  print(prefix,'noisy_onsets',len(schedule),'files',list(tracks),flush=True)
 (output/'README.txt').write_text('Paired 60-second unnormalized WAV files at 8kHz. Identical input mixtures for all processing variants. Raw, DPDF, stock RNNoise and three native-parameter RNNoise variants. These are listening previews, not WER transcripts.\n')
with zipfile.ZipFile(HERE/'RNNoise_Temporal_Onset_Pitch_60s_Listening.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as out:
 for f in sorted(output.glob('*')):out.write(f,f.name)
print('saved',HERE/'RNNoise_Temporal_Onset_Pitch_60s_Listening.zip')