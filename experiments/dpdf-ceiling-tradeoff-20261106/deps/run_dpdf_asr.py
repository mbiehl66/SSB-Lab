#!/usr/bin/env python3
"""SNR-specific WER experiment: develop 2.7kHz, confirm across four bandwidths.

Requires CPython 3.12 plus offline dpdfnet 0.6 / faster-whisper 1.2.1 wheels.
Do NOT run validation before freezing development choices. Report raw WER always.
Unrestricted DPDF and caps 20/25: experimental post-model magnitude floors;
not claims about model-internal suppression or matching live UI controls.
"""
from __future__ import annotations
import argparse,csv,json,re,time
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy import signal
from measure_cf import PROFILES,cf,si_sdr,noise_reduction
FS=16000;START=12*FS
COLUMNS=['phase','speaker','bandwidth_khz','snr_db','profile','method','cap_db','reference_words','errors','wer_pct',
         'si_sdr_db','noise_only_attenuation_db','model_delay_samples','reference','hypothesis']

def tokenize(text):return re.findall(r"[A-Z0-9]+(?:'[A-Z0-9]+)?",text.upper())
def edit_distance(ref,pred):
 r=tokenize(ref);p=tokenize(pred);old=list(range(len(p)+1))
 for i,a in enumerate(r,1):
  new=[i]+[0]*len(p)
  for j,b in enumerate(p,1):new[j]=min(old[j]+1,new[j-1]+1,old[j-1]+int(a!=b))
  old=new
 return old[-1],len(r)

def infer_dpdf(x,onnx_file):
 import dpdfnet
 low=signal.resample_poly(x,1,2).astype(np.float32)
 eng=dpdfnet.StreamEnhancer(model='dpdfnet2_8khz',onnx_path=str(onnx_file))
 out=eng.process(low,sample_rate=8000)
 y=signal.resample_poly(out,2,1).astype(np.float32)
 y=np.pad(y[:len(x)],(0,max(0,len(x)-len(y))))
 # Estimate model delay on 3–11 seconds of known mixed input, after 2s noise.
 a=x[3*FS:11*FS].astype(np.float64)
 b=y[3*FS:11*FS].astype(np.float64)
 corr=signal.correlate(b,a,mode='full',method='fft')
 lags=signal.correlation_lags(len(b),len(a),mode='full')
 allowed=(lags>=0)&(lags<=int(.1*FS))
 delay=int(lags[allowed][np.argmax(corr[allowed])])
 aligned=np.pad(y[delay:],(0,delay)) if delay else y
 return aligned.astype(np.float32),delay

def suppression_floor(x,y,cap_db):
 # This approximates a *post-DPDF* cap, not a native DPDF parameter.
 n=512;hop=128
 _,_,X=signal.stft(x,FS,nperseg=n,noverlap=n-hop,boundary='zeros')
 _,_,Y=signal.stft(y,FS,nperseg=n,noverlap=n-hop,boundary='zeros')
 Z=np.maximum(np.abs(Y),np.abs(X)*10**(-cap_db/20))*np.exp(1j*np.angle(Y))
 _,zz=signal.istft(Z,FS,nperseg=n,noverlap=n-hop,boundary=True)
 return np.pad(zz[:len(x)],(0,max(0,len(x)-len(zz)))).astype(np.float32)

def available_configs(phase,snr,frozen):
 if phase=='development':
  # 2.7kHz only; CF + model settings are tuned jointly.
  return [('000','raw',None)]+[(p,'cf',None) for p in PROFILES if p!='000']+[
    (p,'dpdf',cap) for p in PROFILES for cap in (None,20,25)]
 if frozen is None:raise ValueError('Validation requires --frozen from prior development; no post-hoc optimization')
 selected=frozen[str(float(snr))]
 return list(dict.fromkeys([('000','raw',None),('000','dpdf',20),('000','dpdf',25),
    (selected['profile'],selected['method'],selected.get('cap_db'))]))

def main():
 p=argparse.ArgumentParser()
 p.add_argument('--dataset',required=True);p.add_argument('--phase',choices=['development','validation'],required=True)
 p.add_argument('--output',required=True);p.add_argument('--dpdf-model',required=True);p.add_argument('--whisper-dir',required=True)
 p.add_argument('--frozen');p.add_argument('--dry-run',action='store_true')
 p.add_argument('--snrs',default='');p.add_argument('--bands',default='')
 a=p.parse_args();source=Path(a.dataset);m=json.loads((source/'manifest.json').read_text())
 frozen=json.loads(Path(a.frozen).read_text())['selection'] if a.frozen else None
 selected_snrs=set(map(float,a.snrs.split(','))) if a.snrs else set(m['snrs_db'])
 selected_bands=set(a.bands.split(',')) if a.bands else ({'2.7'} if a.phase=='development' else set(m['bandwidths_hz']))
 todo=[]
 for speaker,case in m['cases'].items():
  if case['cohort']!=a.phase:continue
  for c in case['conditions'].values():
   snr=float(c['snr_db']);band=str(c['bandwidth_khz'])
   if snr not in selected_snrs or band not in selected_bands:continue
   todo.append((speaker,case,c,available_configs(a.phase,snr,frozen)))
 print(f'{a.phase}: {len(todo)} matched conditions / {sum(len(t[3]) for t in todo)} rows')
 if a.dry_run:return
 import dpdfnet
 from faster_whisper import WhisperModel
 whisper=WhisperModel(a.whisper_dir,device='cpu',compute_type='int8',cpu_threads=3,num_workers=1)
 output=Path(a.output);output.parent.mkdir(parents=True,exist_ok=True)
 prior=set()
 if output.exists():
  with output.open(newline='') as f:
   for v in csv.DictReader(f):prior.add((v['speaker'],v['bandwidth_khz'],v['snr_db'],v['profile'],v['method'],v['cap_db']))
 with output.open('a',newline='') as f:
  wr=csv.DictWriter(f,fieldnames=COLUMNS)
  if f.tell()==0:wr.writeheader()
  for speaker,case,c,configs in todo:
   snr=float(c['snr_db']);band=float(c['bandwidth_khz'])
   raw,_=sf.read(source/c['audio']['raw'],dtype='float32')
   clean,_=sf.read(source/c['audio']['clean'],dtype='float32')
   by_profile={};outputs={};inference={}
   for profile,method,cap in configs:
    token=(speaker,str(band),str(snr),profile,method,'' if cap is None else str(cap))
    if token in prior:continue
    if profile not in by_profile:by_profile[profile]=cf(raw,PROFILES[profile])
    proc=by_profile[profile];delay=''
    if method=='raw':y=raw
    elif method=='cf':y=proc
    else:
     if profile not in inference:inference[profile]=infer_dpdf(proc,a.dpdf_model)
     y,delay=inference[profile]
     if cap is not None:y=suppression_floor(proc,y,cap)
    segments,_=whisper.transcribe(y[START:],language='en',beam_size=1,temperature=0,
       vad_filter=False,condition_on_previous_text=False,without_timestamps=True,max_new_tokens=128)
    transcript=' '.join(s.text.strip() for s in segments)
    errors,n=edit_distance(case['reference'],transcript)
    row=dict(phase=a.phase,speaker=speaker,bandwidth_khz=band,snr_db=snr,profile=profile,method=method,
      cap_db=cap if cap is not None else '',reference_words=n,errors=errors,wer_pct=round(100*errors/n,4),
      si_sdr_db=round(si_sdr(clean[START:],y[START:]),3),
      noise_only_attenuation_db=round(noise_reduction(raw,y),3),model_delay_samples=delay,
      reference=case['reference'],hypothesis=transcript)
    wr.writerow(row);f.flush();prior.add(token)
    print(speaker,band,snr,profile,method,cap,errors,'/',n,flush=True)
if __name__=='__main__':main()
