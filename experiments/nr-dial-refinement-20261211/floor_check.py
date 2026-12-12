from pathlib import Path
import json,csv
import numpy as np
from eval_lib import *
from optimize import BASE,apply,analyze,atten
from faster_whisper import WhisperModel
from scipy import signal as sig
P=Path(__file__).parent; M=json.loads((P/'manifest.json').read_text());aid=M['asr']; mp=Path('/tmp/nr_dial_asr'); assert digest((mp/'model.bin').read_bytes())==aid['model_sha256']; assert digest((mp/'tokenizer.json').read_bytes())==aid['tokenizer_sha256']
model=WhisperModel(str(mp),device='cpu',compute_type='int8',cpu_threads=1,local_files_only=True)
def transcribe(a):
 seg,_=model.transcribe(sig.resample_poly(a,2,1),language='en',beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False);return ' '.join(s.text for s in seg)
cache=Cache(P/'floor_cache.jsonl',aid,transcribe)
for l in (P/'new_cache.jsonl').read_text().splitlines():
 r=json.loads(l);cache.rows.setdefault(r['key'],r)
cs=build_cases('/mnt/data','dev',8)[4:]; ps=[r['power'] for r in json.loads((P/'profile.json').read_text())['levels']]; rows=[];ac=[]
floors=[.1,.085,.07,.05];
for c in cs:
 for snr in SNR_LIST:
  s,n=mixture(c,snr,1);a=analyze(s,n,256);o=c['offset']
  for level in range(12,16):
   for label,floor in [('fixed',.1),('graded',floors[level-12])]:
    sp,np_=apply(s,n,{**BASE,'power':ps[level-1],'floor':floor},a);ac.append(dict(case=c['id'],snr=snr,level=level,method=label,floor=floor,noise=atten(n[o:],np_[o:]),speech=atten(s[o:],sp[o:])))
  if snr not in [-5,-10]:continue
  for floor in [.1,.07,.05]:
   level=12 if snr==-5 else 15; p=ps[level-1];sp,np_=apply(s,n,{**BASE,'power':p,'floor':floor},a);r=cache.score((sp+np_)[o:],c['ref']);rows.append(dict(case=c['id'],speaker=c['speaker'],snr=snr,method=f'floor{floor}',noise_att_db=atten(n[o:],np_[o:]),speech_att_db=atten(s[o:],sp[o:]),**r)); print(snr,c['speaker'],floor,r['N']-r['S']-r['D'],flush=True)
   with (P/'floor_observations.jsonl').open('w') as f:f.writelines(json.dumps(r)+'\n' for r in rows)
with (P/'floor_acoustic.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=ac[0]);w.writeheader();w.writerows(ac)
summary=pooled(rows)
with (P/'floor_summary.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=summary[0]);w.writeheader();w.writerows(summary)
print('DONE',len(rows),len(ac))
