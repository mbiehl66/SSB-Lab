#!/usr/bin/env python3
"""Causal-gated native RNNoise gain/pitch pilot. Offline schedule from a
stock RNNoise VAD pass; detector itself uses no future frames or oracle speech.
This is NOT a validated one-pass real-time implementation. Tuning on only
2035/2086; 2277/7976 reserved for validation and untouched at selection.
"""
import os,sys,csv,time,json,ctypes,argparse
from pathlib import Path
sys.path.insert(0,'/mnt/data/rn_rnd')
sys.path.insert(0,'/mnt/data/rnnoise_threeway')
from native_gain_experiment import load_dataset,solar_noise,prepare_input,dpdf_process,ASR_MODEL,DPDF_MODEL,transcribe,edits,write_csv,native_stock
from rn_variants import get_onsets,Parameters
from faster_whisper import WhisperModel
import numpy as np
ROOT=Path(__file__).resolve().parent
LIB=ROOT/'librn_gain_hook.so'
# power, floorall, floorvoice, onset_floor, vad_thr, onset_thr, duration_frames, pitch, release
CONFIGS=[
 ('stock', 1,0,0,0,.6,.5,0,1,0),
 ('smo80',1,0,0,0,.6,.5,0,1,.80),
 ('gate025',1,0,0,.25,.6,.65,4,1,0),
 ('gate040',1,0,0,.40,.6,.65,4,1,0),
 ('gate025_sm80',1,0,0,.25,.6,.65,4,1,.80),
 ('gate040_sm80',1,0,0,.40,.6,.65,4,1,.80),
 ('gate025_sm80_pitch05',1,0,0,.25,.6,.65,4,.5,.80),
 ('gate025_sm80_pitch00',1,0,0,.25,.6,.65,4,0,.80),
 ('gate040_sm80_pitch05',1,0,0,.40,.6,.65,4,.5,.80),
 ('pitch05',1,0,0,0,.6,.5,0,.5,0),
 ('pitch00',1,0,0,0,.6,.5,0,0,0),
]
class Ctl:
 def __init__(self):
  self.dll=ctypes.CDLL(str(LIB)); d=self.dll
  d.rn_gain_set.argtypes=[ctypes.c_float]*6+[ctypes.c_int]
  d.rn_pitch_set.argtypes=[ctypes.c_float]
  d.rn_temporal_set.argtypes=[ctypes.c_float]
  d.rn_schedule_set.argtypes=[ctypes.POINTER(ctypes.c_int),ctypes.c_int]
  d.rn_gain_stats.argtypes=[ctypes.POINTER(ctypes.c_ulong)]*2
  d.rn_temporal_stats.argtypes=[ctypes.POINTER(ctypes.c_ulong)]*2
 def set(self,row,schedule):
  _,pow,fl,vo,on,v,t,frames,pitch,rho=row
  self.dll.rn_gain_set(pow,fl,vo,on,v,t,frames)
  self.dll.rn_temporal_set(rho)
  self.dll.rn_pitch_set(pitch)
  if schedule is None:self.dll.rn_schedule_clear()
  else:
   values=np.asarray(schedule,np.int32)
   assert np.all(np.diff(values)>0) if len(values)>1 else True
   self.dll.rn_schedule_set(values.ctypes.data_as(ctypes.POINTER(ctypes.c_int)),len(values))
 def stats(self):
  v=[ctypes.c_ulong() for _ in range(4)]
  self.dll.rn_gain_stats(ctypes.byref(v[0]),ctypes.byref(v[1]))
  self.dll.rn_temporal_stats(ctypes.byref(v[2]),ctypes.byref(v[3]))
  return [z.value for z in v]

def run(args):
 if os.path.realpath(os.environ.get('LD_PRELOAD',''))!=str(LIB.resolve()):raise RuntimeError('LD_PRELOAD mismatch')
 out=Path(args.output);out.mkdir(exist_ok=True,parents=True)
 corpus=load_dataset(args.speakers,ROOT.parent/'temporal_v1'/'development'/'audio_cache')
 asr=WhisperModel(str(ASR_MODEL),device='cpu',compute_type='int8',cpu_threads=args.threads,num_workers=1)
 solar=solar_noise();ctl=Ctl();p=Parameters()
 csvpath=out/'observations.csv';rows=list(csv.DictReader(csvpath.open())) if csvpath.exists() else []
 done={(x['clip_id'],x['noise'],str(x['snr_db']),x['config']) for x in rows}
 configs=[c for c in CONFIGS if args.configs is None or c[0] in args.configs]
 for meta,clean in corpus:
  for noise in args.noises:
   for snr in args.snr:
    rng=np.random.default_rng(20261108+int(meta['speaker_id'])*53+snr*109+(0 if noise=='gaussian' else 123))
    mixed=prepare_input(clean,noise,snr,rng,solar)
    ctl.set(CONFIGS[0],None);stock,vad=native_stock(mixed)
    schedule=get_onsets(mixed,vad,p)
    candidates=[]
    if args.baselines:
     candidates.extend([('raw',mixed,[0]*4),('dpdfnet2',dpdf_process(mixed,DPDF_MODEL),[0]*4),('stock',stock,[0]*4)])
    for config in configs:
     name=config[0]
     if (meta['clip_id'],noise,str(snr),name) in done or (name=='stock' and args.baselines):continue
     ctl.set(config, schedule if ('gate' in name) else None)
     if name=='stock':wave=stock;diag=[0]*4
     else:wave,_=native_stock(mixed);diag=ctl.stats()
     candidates.append((name,wave,diag))
    for name,wave,diag in candidates:
     key=(meta['clip_id'],noise,str(snr),name)
     if key in done:continue
     hyp=transcribe(asr,wave,float(meta['eval_start_s']))
     e=edits(meta['eval_reference_text'],hyp)
     row={'clip_id':meta['clip_id'],'speaker_id':meta['speaker_id'],'noise':noise,'snr_db':snr,'config':name,**e,'n_detector_onsets':len(schedule),'changed_frames':diag[0],'trigger_count':diag[1], 'smoothing_frames':diag[2],'onset_protected_frames':diag[3],'reference':meta['eval_reference_text'],'hypothesis':hyp}
     rows.append(row);done.add(key)
     tmp=csvpath.with_suffix('.tmp');write_csv(tmp,rows);tmp.replace(csvpath)
     print(f'{meta["clip_id"]} {noise} {snr:+d} {name} WER={e["wer"]:.1f}% S={e["S"]} D={e["D"]} I={e["I"]} onsets={len(schedule)} applied={diag[1]}',flush=True)
  print('SPEAKER_COMPLETE',meta['clip_id'],flush=True)
 print('COMPLETE',len(rows),flush=True)
if __name__=='__main__':
 a=argparse.ArgumentParser()
 a.add_argument('--speakers',nargs='+',type=int,default=[2035,2086]);a.add_argument('--noises',nargs='+',default=['gaussian','solar']);a.add_argument('--snr',nargs='+',type=int,default=[-10,-5,0,5]);a.add_argument('--configs',nargs='+');a.add_argument('--baselines',action='store_true');a.add_argument('--threads',type=int,default=3);a.add_argument('--output',default=str(ROOT/'development'))
 run(a.parse_args())