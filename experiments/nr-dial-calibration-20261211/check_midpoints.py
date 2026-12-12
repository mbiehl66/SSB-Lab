from pathlib import Path
import json,csv,sys,os
import numpy as np, scipy
from scipy import signal as sig
from faster_whisper import WhisperModel
from optimize import apply,atten
from eval_lib import *
P=Path(__file__).parent
M=json.loads(Path('/tmp/nr_dial_source/nr_mask_opt/manifest.json').read_text()); aid=M['asr']; mp=Path('/tmp/nr_dial_asr'); assert digest((mp/'model.bin').read_bytes())==aid['model_sha256']; assert digest((mp/'tokenizer.json').read_bytes())==aid['tokenizer_sha256']
model=WhisperModel(str(mp),device='cpu',compute_type='int8',cpu_threads=3,local_files_only=True)
def transcribe(a):
 seg,_=model.transcribe(sig.resample_poly(a,2,1),language='en',beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False);return ' '.join(s.text for s in seg)
cache=Cache(P/'new_cache.jsonl',aid,transcribe)
# The original archive includes new results and raw scores for independent validation. Raw frozen scores from earlier archive.
import zipfile
for zpath in ['/mnt/data/SSB_conventional_matched_20261211.zip','/mnt/data/SSB_NR_compact_20261211.zip','/mnt/data/SSB_mask_optimization_20261211.zip']:
 with zipfile.ZipFile(zpath) as z:
  for name in z.namelist():
   if name.endswith('cache.jsonl') or name.endswith('asr_cache.jsonl'):
    for line in z.read(name).decode().splitlines():
     r=json.loads(line);cache.rows.setdefault(r['key'],r)
profiles=json.loads((P/'profile.json').read_text())['levels']; cs=build_cases('/mnt/data','test',4); assert [{k:v for k,v in c.items() if k!='clean'} for c in cs]==M['frozen_cases']
# Evaluate nearest real dial position at 5-dB anchor SNRs; no changes to parameters based on test results.
path=P/'midpoint_observations.jsonl';rows=[json.loads(l) for l in path.read_text().splitlines()] if path.exists() else [];done={(r['case'],r['snr'],r['method']) for r in rows}
for snr in [12.5,7.5,2.5,-2.5,-7.5]:
 q=min(profiles,key=lambda v:abs(v['calibration_snr']-snr))
 for c in cs:
  o=c['offset'];s,n=mixture(c,snr,0);ps,pn=apply(s,n,q)
  for m,ss,nn in [('NR off',s,n),('dial',ps,pn)]:
   if (c['id'],snr,m) in done:continue
   a=np.ascontiguousarray((ss+nn)[o:],dtype='<f4');key=digest(a.tobytes()+json.dumps([aid,c['ref'],'word-regex-v1'],sort_keys=True).encode());hit=key in cache.rows
   # New midpoint raw conditions have no previous cached reference.
   r=cache.score(a,c['ref']);row=dict(case=c['id'],speaker=c['speaker'],snr=snr,method=m,level=q['level'] if m=='dial' else 0,power=q['power'] if m=='dial' else 0,cache_hit=hit,noise_att_db=atten(n[o:],nn[o:]),speech_att_db=atten(s[o:],ss[o:]),**r);rows.append(row)
   with path.open('a') as f:f.write(json.dumps(row)+'\n')
  print('WRR',snr,c['speaker'],len(rows),flush=True)
  out=pooled(rows)
  with (P/'midpoint_summary.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=out[0].keys());w.writeheader();w.writerows(out)
