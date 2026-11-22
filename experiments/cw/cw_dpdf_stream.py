#!/usr/bin/env python3
"""DeepCW multi: actual app 20 ms causal DPDFNet stream; no blanker/RNNoise.
DPDFNet-8 SSB checkpoint from Git. Optionally user's byte-verified DPDFNet-2 8k.
"""
import argparse,hashlib,json,sys,time
from pathlib import Path
from collections import defaultdict
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"app"/"SSB_Speech_Lab_v4_2_0")]
from experiments.cw.two_station_filters import make_signal,decode,SR
from ssb.suppression.neural.neural_stream import StreamBackend,StatefulDpdfStream,DPDF_SSB_MODEL
SHA2="6218f1dbd6e4bac5768c63b7d899fe7b84b3788f2a35c4e246d4ab0946165c5d"
def process(x,mode,model2):
 b=StreamBackend('dpdfnet',packet_ms=20)
 if mode=='dpdf2':
  if hashlib.sha256(model2.read_bytes()).hexdigest()!=SHA2:
   raise RuntimeError('DPDFNet2 checkpoint differs from user upload')
  b.model=StatefulDpdfStream('dpdfnet2_8khz',onnx_path=model2)
 if mode=='dpdf8' and (b.model.native_sr!=16000 or not DPDF_SSB_MODEL.is_file()):
  raise RuntimeError('Repo DPDFNet8 SSB fine-tune unavailable')
 y=np.empty_like(x)
 for i in range(0,len(x),960):y[i:i+960]=b.process(x[i:i+960])
 b.close()
 return y
def main():
 p=argparse.ArgumentParser()
 p.add_argument('--dpdf2',type=Path,default=None)
 p.add_argument('--out',default='experiments/cw/cw_dpdf_results.jsonl')
 a=p.parse_args()
 sha8=hashlib.sha256(DPDF_SSB_MODEL.read_bytes()).hexdigest()
 ok2=a.dpdf2 is not None and a.dpdf2.is_file()
 if ok2 and hashlib.sha256(a.dpdf2.read_bytes()).hexdigest()!=SHA2:
  print("MODEL_2_NOT_IDENTICAL_TO_UPLOAD_SKIP",flush=True);ok2=False
 modes=['raw','dpdf8']+(['dpdf2'] if ok2 else [])
 print('ACTUAL_DPDF8_SSB_SHA',sha8,'DPDF2_VERIFIED',ok2,
       'MODES',modes,flush=True)
 out=Path(a.out);out.parent.mkdir(parents=True,exist_ok=True)
 rows=[]
 with out.open('w') as f:
  for seed in (11,23):
   for offset in (25,40,60,100):
    for snr in (-8,0,30):
     x,events=make_signal(offset,snr,seed,False)
     x=np.pad(x,(0,(-len(x))%960))
     for mode in modes:
      t=time.perf_counter()
      y=x if mode=='raw' else process(x,mode,a.dpdf2)
      result=decode(y,offset)
      rec=dict(seed=seed,offset_hz=offset,snr_db=snr,profile=mode,
         input_rms=round(float(np.sqrt(np.mean(x*x))),7),
         output_rms=round(float(np.sqrt(np.mean(y*y))),7),
         elapsed_s=round(time.perf_counter()-t,2),**result)
      rows.append(rec);f.write(json.dumps(rec)+'\n');f.flush()
      print('CASE',json.dumps({k:rec[k] for k in (
       'seed','offset_hz','snr_db','profile','cer','cer_A','cer_B',
       'station_count','opened_hz','input_rms','output_rms','elapsed_s')}),flush=True)
 ag=defaultdict(list);cells=defaultdict(list)
 for r in rows:
  ag[r['profile']].append(r['cer'])
  cells[(r['offset_hz'],r['snr_db'],r['profile'])].append(r['cer'])
 summary=dict(n=len(rows),sha8=sha8,sha2=SHA2 if ok2 else None,
  profiles=modes,overall={k:round(float(np.mean(v)),5) for k,v in sorted(ag.items())},
  cells=[dict(offset_hz=k[0],snr_db=k[1],profile=k[2],n=len(v),
      mean_cer=round(float(np.mean(v)),5)) for k,v in sorted(cells.items())],
  method='Actual app 20ms StreamBackend at 48k to DeepCW multi; synthetic known truth 23 WPM alternating operators; shared Gaussian noise; no blanker/RNNoise')
 out.with_suffix('.summary.json').write_text(json.dumps(summary,indent=2))
 print('SUMMARY_JSON',json.dumps(summary),flush=True)
if __name__=='__main__':main()
