"""Paired, unprocessed-level (no per-track loudness matching) listening WAVs."""
from pathlib import Path
import numpy as np
import soundfile as sf
import run_regular_radio as r
OUT=Path(__file__).resolve().parent/'listening'
OUT.mkdir(exist_ok=True)
noise=r.load_noise()
CASES=[('2078-142845-0031',0),('174-84280-0001',5)]
for clip_id,snr in CASES:
 x,clean,n,ref,skip,path=r.clip(clip_id,noise,snr)
 front=r.front_end(x)
 light=r.conventional(front,'W05T15S25')
 # Use explicit model and measured waveform alignment, same as WER tests.
 raw_dp=r.align(r.dpdf(x),640)
 front_dp=r.align(r.dpdf(front),640)
 light_dp=r.align(r.dpdf(light),640)
 raw_cap20=r.spectral_floor(x,raw_dp,20)
 tracks={'raw':x,'front':front,'front_dpdf_full':front_dp,
         'light_conv_dpdf_full':light_dp,'raw_dpdf_full':raw_dp,
         'raw_dpdf_cap20':raw_cap20}
 # Same peak scaling to all tracks in a comparison, not loudness matching.
 peak=max(float(np.max(np.abs(y))) for y in tracks.values())
 scale=min(1,0.98/max(peak,1.e-12))
 for k,y in tracks.items():
  sf.write(str(OUT/(f'{clip_id}_SNR_{snr:+}_'+k+'.wav')),
           y*scale,r.FS,subtype='PCM_16')
 print('Wrote',len(tracks),'matched files for',clip_id,snr,'common gain',round(scale,3),flush=True)