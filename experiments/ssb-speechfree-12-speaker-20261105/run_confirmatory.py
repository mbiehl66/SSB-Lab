#!/usr/bin/env python3
"""Fixed, speaker-disjoint SSB noise confirmation. Not a tuning sweep.

12 new dev-clean speakers; one target voice + exact-SNR synthetic speech-free receiver-like
white or colored hiss. No additional receiver front end. 10 second warm up, scored only after.
Processing choices fixed before any new WER; no model training or retuning.
"""
from __future__ import annotations
import argparse,csv,json,sys,os,time
from pathlib import Path
import numpy as np
from scipy import signal
import soundfile as sf
_BASE=Path(__file__).resolve()
for _candidate in (_BASE.parent/'deps',_BASE.parents[1]/'ssb-bandwidth-robustness-20261105',Path('/mnt/data/ssb_bandwidth_20261105')):
 if (_candidate/'run_dpdf_asr.py').exists():
  sys.path.insert(0,str(_candidate));break
else:raise RuntimeError('Missing companion SSB bandwidth benchmark scripts (run_dpdf_asr.py, measure_cf.py)')
from measure_cf import cf,si_sdr,noise_reduction
from run_dpdf_asr import infer_dpdf,suppression_floor,edit_distance,START
from faster_whisper import WhisperModel

FS=16000
ROOT=Path(__file__).parent
COLUMNS=['speaker','target_id','noise_type','snr_db','path','wiener_pct','mask_pct','spectral_pct','cap_db','reference_words','errors','wer_pct','si_sdr_db','noise_attenuation_db','model_delay_samples','reference','hypothesis']
PROFILES={'raw':(0,0,0),'direct':(0,0,0),'cf_light':(0,10,45),'cf_strong':(5,30,65)}
METHODS=os.environ.get('SSB_CONFIRM_METHODS','raw,cf_light,cf_strong,direct20,direct25,light20,strong20').split(',')

def rms(x):return float(np.sqrt(np.mean(np.asarray(x,dtype=np.float64)**2)))

def speaker_source(sid,src):
 chapter=next((src/sid).iterdir())
 refs={k:t for k,t in (l.strip().split(' ',1) for l in next(chapter.glob('*.trans.txt')).read_text().splitlines())}
 aud=[]
 for p in sorted(chapter.glob('*.flac')):
  uid=p.stem;length=sf.info(p).duration;n=len(refs[uid].split())
  aud.append((p,uid,n,length))
 # fixed deterministic target rule independent of SNR and ASR; prioritize 30-75 words
 opts=[a for a in aud if 30<=a[2]<=75 and 7<=a[3]<=20]
 if not opts:raise ValueError(f'No eligible utterance for {sid}')
 target=sorted(opts,key=lambda a:a[1])[0]
 speech,sr=sf.read(target[0],dtype='float32');assert sr==FS
 warm=np.concatenate([sf.read(p,dtype='float32')[0] for p,uid,_,_ in aud if uid!=target[1]])
 if len(warm)<10*FS:raise ValueError(f'Insufficient 10 s warmup for {sid}')
 return target[1],refs[target[1]],np.r_[warm[:FS*10],speech].astype('float32')

def make_mixture(sid,speech,noise_type,snr):
 # All sources filtered once, *before mixing*; no receiver front-end on mixture.
 sos=signal.butter(4,[250,2950],btype='bandpass',fs=FS,output='sos')
 clean=np.r_[np.zeros(2*FS,dtype='float32'),signal.sosfiltfilt(sos,speech).astype('float32')]
 seed=20261105+97*int(sid)+(1000000 if noise_type=='colored' else 0)
 n=np.random.default_rng(seed).standard_normal(len(clean)).astype('float32')
 if noise_type=='colored':
  # Approximately 1/sqrt(f) amplitude slope across the audible SSB passband
  spec=np.fft.rfft(n.astype('float64'))
  freqs=np.fft.rfftfreq(len(n),1/FS)
  shape=np.maximum(freqs,70.)**(-0.5)
  n=np.fft.irfft(spec*shape,n=len(n)).astype('float32')
 n=signal.sosfiltfilt(sos,n).astype('float32')
 scale=rms(clean[START:])/rms(n[START:])*10**(-float(snr)/20)
 noise=n*scale;mixture=clean+noise
 # common fixed gain protects clipping for all signal paths, no method normalization
 gain=min(1.,0.88/max(np.max(np.abs(clean)),np.max(np.abs(mixture))))
 clean*=gain;mixture*=gain;noise*=gain
 measured=20*np.log10(rms(clean[START:])/rms(noise[START:]))
 assert abs(measured-float(snr))<0.0005
 assert np.max(np.abs(mixture))<0.96
 assert np.max(np.abs(mixture-clean-noise))<1e-5
 return clean,noise,mixture,measured

def infer_once(audio,model):
 y,d=infer_dpdf(audio,model)
 assert d in range(0,1600)
 return y,d

def run(args):
 src=ROOT/'source';out=ROOT/'results'/f'holdout_{args.noise}{os.environ.get("SSB_RESULT_SUFFIX", "")}.csv'
 model=WhisperModel(args.whisper,device='cpu',compute_type='int8',cpu_threads=3,num_workers=1)
 prev=set()
 if out.exists():
  with out.open() as f:
   for row in csv.DictReader(f):prev.add((row['speaker'],row['snr_db'],row['path']))
 speaker_filter=set(os.environ.get('SSB_CONFIRM_SPEAKERS','').split(',')) if os.environ.get('SSB_CONFIRM_SPEAKERS') else None
 src_cases={sid:speaker_source(sid,src) for sid in sorted(p.name for p in src.iterdir() if p.is_dir()) if speaker_filter is None or sid in speaker_filter}
 with out.open('a',newline='') as f:
  wr=csv.DictWriter(f,fieldnames=COLUMNS)
  if f.tell()==0:wr.writeheader()
  for sid,(target_id,ref,speech) in src_cases.items():
   for snr in args.snrs:
    clean,n,mix,measured=make_mixture(sid,speech,args.noise,snr)
    cfl=cf(mix,PROFILES['cf_light'])
    cfs=cf(mix,PROFILES['cf_strong'])
    aud={'raw':mix,'cf_light':cfl,'cf_strong':cfs}
    delay={k:'' for k in aud}
    needed=[k for k in METHODS if (sid,str(float(snr)),k) not in prev]
    if not needed:continue
    if 'direct20' in needed or 'direct25' in needed:
     y,d=infer_once(mix,args.dpdf)
     aud['direct20']=suppression_floor(mix,y,20)
     aud['direct25']=suppression_floor(mix,y,25)
     delay.update({'direct20':d,'direct25':d})
    if 'light20' in needed:
     y,d=infer_once(cfl,args.dpdf);aud['light20']=suppression_floor(cfl,y,20);delay['light20']=d
    if 'strong20' in needed:
     y,d=infer_once(cfs,args.dpdf);aud['strong20']=suppression_floor(cfs,y,20);delay['strong20']=d
    for path in METHODS:
     if path not in needed:continue
     audio=aud[path]
     segments,_=model.transcribe(audio[START:],language='en',beam_size=1,temperature=0,
       vad_filter=False,condition_on_previous_text=False,without_timestamps=True,max_new_tokens=128)
     text=' '.join(s.text.strip() for s in segments)
     e,w=edit_distance(ref,text)
     p=PROFILES['cf_light'] if path in ('cf_light','light20') else PROFILES['cf_strong'] if path in ('cf_strong','strong20') else (0,0,0)
     wr.writerow(dict(speaker=sid,target_id=target_id,noise_type=args.noise,snr_db=float(snr),path=path,
       wiener_pct=p[0],mask_pct=p[1],spectral_pct=p[2],cap_db=20 if path.endswith('20') else 25 if path.endswith('25') else '',
       reference_words=w,errors=e,wer_pct=round(100*e/w,4),si_sdr_db=round(si_sdr(clean[START:],audio[START:]),3),
       noise_attenuation_db=round(noise_reduction(mix,audio),3),model_delay_samples=delay[path],reference=ref,hypothesis=text))
     f.flush()
     prev.add((sid,str(float(snr)),path))
     print(args.noise,sid,snr,path,e,'/',w,flush=True)
 print('saved',out)

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--noise',choices=['white','colored'],default='white');p.add_argument('--snrs',type=float,nargs='+',default=[-5.,0.,5.]);p.add_argument('--dpdf',default='/mnt/data/dpdfnet2_8khz(1).onnx');p.add_argument('--whisper',default='/mnt/data/ssb_bandwidth_20261105/whisper_model')
 run(p.parse_args())
