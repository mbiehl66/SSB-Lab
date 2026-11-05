#!/usr/bin/env python3
"""Recreate controlled SSB Gaussian-noise controls from LibriSpeech dev-clean.

Needs: NumPy, SciPy, SoundFile. Supply an extracted dev-clean corpus.
Uses repository's original conventional broadband_chain; no hidden QSO audio.
"""
from pathlib import Path
import argparse,json,sys
import numpy as np
import soundfile as sf
from scipy import signal

FS=16000
SNRS=(-10.,-7.5,-5.,-2.5,0.,2.5,5.,10.)
CASES={
 '174':('174-84280-0001',['174-84280-0002']),
 '2078':('2078-142845-0031',['2078-142845-0027','2078-142845-0001']),
}
PROFILES={'raw':None,'cf_2_10_20':(2,10,20),
          'cf_5_15_25':(5,15,25),'cf_5_30_65':(5,30,65)}

def rms(x):
 return float(np.sqrt(np.mean(np.asarray(x,dtype=np.float64)**2)))
def read(corpus,id):
 speaker,chapter=id.split('-')[:2]
 root=corpus/speaker/chapter
 audio,sr=sf.read(root/(id+'.flac'),dtype='float32')
 if sr!=FS:raise ValueError(f'unexpected sample rate {sr}')
 transcript=root/(speaker+'-'+chapter+'.trans.txt')
 reference=next(t.split(' ',1)[1] for t in transcript.read_text().splitlines() if t.startswith(id+' '))
 return audio,reference
def generate(corpus,output,chain_path=None):
 corpus=Path(corpus);output=Path(output)
 output.mkdir(parents=True,exist_ok=True)
 (output/'audio').mkdir(exist_ok=True)
 sos=signal.butter(4,[250,2950],btype='bandpass',fs=FS,output='sos')
 def bp(x):return signal.sosfiltfilt(sos,x).astype('float32')
 if chain_path is None:
  chain_path=Path(__file__).resolve().parents[2]/'app/SSB_Speech_Lab_v4_2_0/broadband_chain.py'
 sys.path.insert(0,str(Path(chain_path).resolve().parent))
 from broadband_chain import run_chain
 def cf(x,p):
  if p is None:return x.copy()
  w,t,s=p
  return run_chain(x,FS,['multi','mask','spectral'],
    {'multi':bool(w),'mask':bool(t),'spectral':bool(s)},
    {'multi':w/100,'mask':t/100,'spectral':s/100})
 manifest={'version':'single-speaker-ssb-gaussian-20261105',
   'sample_rate':FS,'warmup_seconds':10,'snrs':SNRS,
   'noise':'seeded Gaussian bandpass 250-2950 Hz, no recorded sound',
   'profiles':PROFILES,'cases':{}}
 for speaker,(target,warmids) in CASES.items():
  target_audio,ref=read(corpus,target)
  warm=np.concatenate([read(corpus,k)[0] for k in warmids])
  assert len(warm)>=FS*10
  clean=bp(np.r_[warm[:FS*10],target_audio])
  noise_unscaled=bp(np.random.default_rng(20261105+int(speaker)*97).standard_normal(len(clean)))
  info={'target_id':target,'warmup_ids':warmids,'reference':ref,'tracks':{}}
  for snr in SNRS:
   scale=rms(clean[FS*10:])/rms(noise_unscaled[FS*10:])*10**(-snr/20)
   noise=(scale*noise_unscaled).astype('float32')
   raw=(clean+noise).astype('float32')
   tracks={'clean':clean,'noise':noise,**{k:cf(raw,p) for k,p in PROFILES.items()}}
   assert abs(20*np.log10(rms(clean[FS*10:])/rms(noise[FS*10:]))-snr)<0.001
   gain=min(1.,.93/max(np.max(np.abs(z)) for z in tracks.values()))
   name=f'{snr:+g}';paths={}
   for k,z in tracks.items():
    fname=f'{speaker}_snr_{name}_{k}.flac'
    sf.write(output/'audio'/fname,(gain*z).astype('float32'),FS,subtype='PCM_16')
    paths[k]='audio/'+fname
   info['tracks'][name]={'realized_snr_db':snr,'playback_gain':gain,'audio':paths}
  manifest['cases'][speaker]=info
 (output/'manifest.json').write_text(json.dumps(manifest,indent=2))
 return manifest
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('--corpus',required=True,help='Path to LibriSpeech/dev-clean')
 p.add_argument('--out',required=True)
 p.add_argument('--chain-path',default=None)
 a=p.parse_args()
 data=generate(a.corpus,a.out,a.chain_path)
 print('Generated',sum(len(x['tracks']) for x in data['cases'].values()),'speaker/SNR cases')
