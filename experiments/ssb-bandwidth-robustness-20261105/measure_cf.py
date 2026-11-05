#!/usr/bin/env python3
"""Objective *non-ASR* acoustic screening for conventional filter profiles.

Does not infer intelligibility or choose neural presets. ASR and DPDF are
reproduced separately with run_asr_dpdf.py on a compatible Python 3.12 host.
"""
import argparse,csv,json,time,sys,os
from pathlib import Path
import numpy as np
import soundfile as sf
try:
 from broadband_chain import run_chain
except ModuleNotFoundError:
 sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'app/SSB_Speech_Lab_v4_2_0'))
 from broadband_chain import run_chain
FS=16000;START=12*FS
PROFILES={'000':(0,0,0),'L00535':(0,5,35),'L01045':(0,10,45),
 'L21050':(2,10,50),'L51525':(5,15,25),'L51555':(5,15,55),
 'STRONG53065':(5,30,65)}
FIELDS=['cohort','speaker','snr_db','bandwidth_khz','profile','wiener_pct','mask_pct','spectral_pct','si_sdr_db','noise_only_attenuation_db','processing_ms']

def cf(x,p):
 w,m,s=p
 if not any(p):return x.copy()
 return run_chain(x,FS,['multi','mask','spectral'],
    {'multi':w>0,'mask':m>0,'spectral':s>0},
    {'multi':w/100,'mask':m/100,'spectral':s/100})

def si_sdr(a,b):
 a=np.asarray(a,dtype=np.float64).copy();b=np.asarray(b,dtype=np.float64).copy()
 a-=a.mean();b-=b.mean();k=(np.dot(a,b))/(np.dot(a,a)+1e-15)
 return float(10*np.log10((np.sum((k*a)**2)+1e-15)/(np.sum((b-k*a)**2)+1e-15)))

def noise_reduction(input,output):
 # After first 0.75 s of initial adaptation, while target speaker is silent.
 u=np.asarray(input[int(.75*FS):int(1.9*FS)],dtype=np.float64)
 v=np.asarray(output[int(.75*FS):int(1.9*FS)],dtype=np.float64)
 return float(20*np.log10((np.sqrt(np.mean(u*u))+1e-15)/(np.sqrt(np.mean(v*v))+1e-15)))

def run(root,out,cohort='both',bands=None,snrs=None,profiles=None):
 root=Path(root);m=json.loads((root/'manifest.json').read_text())
 bands=set(bands or m['bandwidths_hz']);snrs=set(snrs or m['snrs_db'])
 profiles={k:PROFILES[k] for k in (profiles or PROFILES)}
 saved=set()
 if Path(out).exists():
  with Path(out).open(newline='') as r:
   for row in csv.DictReader(r):saved.add((row['speaker'],float(row['snr_db']),float(row['bandwidth_khz']),row['profile']))
 with Path(out).open('a',newline='') as h:
  wr=csv.DictWriter(h,FIELDS)
  if h.tell()==0:wr.writeheader()
  i=0
  for speaker,case in m['cases'].items():
   if cohort!='both' and case['cohort']!=cohort:continue
   for cond in case['conditions'].values():
    band=float(cond['bandwidth_khz']);snr=float(cond['snr_db'])
    if str(band) not in bands or snr not in snrs:continue
    audio=cond['audio'];x,_=sf.read(root/audio['raw'],dtype='float32')
    clean,_=sf.read(root/audio['clean'],dtype='float32')
    for name,p in profiles.items():
     if (speaker,snr,band,name) in saved:continue
     t=time.monotonic();y=cf(x,p);duration=round((time.monotonic()-t)*1000,1)
     row={'cohort':case['cohort'],'speaker':speaker,'snr_db':snr,'bandwidth_khz':band,
      'profile':name,'wiener_pct':p[0],'mask_pct':p[1],'spectral_pct':p[2],
      'si_sdr_db':round(si_sdr(clean[START:],y[START:]),4),
      'noise_only_attenuation_db':round(noise_reduction(x,y),4),'processing_ms':duration}
     wr.writerow(row);h.flush();i+=1
     if i%30==0:print('completed',i, 'latest',speaker,band,snr,name,flush=True)
 print('complete',i,'CF metric rows')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--dataset',default='dataset');p.add_argument('--out',required=True)
 p.add_argument('--cohort',choices=['development','validation','both'],default='both')
 p.add_argument('--bands',default='');p.add_argument('--snrs',default='');p.add_argument('--profiles',default='')
 a=p.parse_args();run(a.dataset,a.out,a.cohort,a.bands.split(',') if a.bands else None,
  [float(s) for s in a.snrs.split(',')] if a.snrs else None,a.profiles.split(',') if a.profiles else None)
