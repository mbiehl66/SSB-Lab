from pathlib import Path
import json,csv,zipfile,itertools
import numpy as np
from scipy import signal as sig
from faster_whisper import WhisperModel
from optimize import BASE,apply,analyze,atten
from eval_lib import *
P=Path(__file__).parent; OLD=Path('/mnt/data/nr_dial_calibration'); M=json.loads((OLD/'manifest.json').read_text()); aid=M['asr']; mp=Path('/tmp/nr_dial_asr'); assert digest((mp/'model.bin').read_bytes())==aid['model_sha256']; assert digest((mp/'tokenizer.json').read_bytes())==aid['tokenizer_sha256']
model=WhisperModel(str(mp),device='cpu',compute_type='int8',cpu_threads=3,local_files_only=True)
def transcribe(a):
 seg,_=model.transcribe(sig.resample_poly(a,2,1),language='en',beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False);return ' '.join(s.text for s in seg)
cache=Cache(P/'new_cache.jsonl',aid,transcribe)
for zpath in Path('/mnt/data').glob('SSB_*.zip'):
 if not any(k in zpath.name for k in ['calibration','optimization','compact','conventional_matched']):continue
 with zipfile.ZipFile(zpath) as z:
  for name in z.namelist():
   if name.endswith('cache.jsonl') or name.endswith('asr_cache.jsonl'):
    for line in z.read(name).decode().splitlines():
     r=json.loads(line);cache.rows.setdefault(r['key'],r)
old=json.loads((OLD/'profile.json').read_text())['levels']; anchors=[1,4,7,9,12,15]; snrs=[15,10,5,0,-5,-10]
powers={15:[.06,.15,.30],10:[.25,.425,.65],5:[.5,.8,1.05],0:[.8,1.05,1.5],-5:[1.2,1.5,2.0],-10:[1.7,2.2,3.0]}; mins={15:1.,10:2.5,5:4.5,0:6.,-5:8.,-10:9.}
cs=build_cases('/mnt/data','dev',8)[4:]; tests=build_cases('/mnt/data','test',12); frozen=tests[:4]; hold=tests[8:12]; assert [{k:v for k,v in c.items() if k!='clean'} for c in frozen]==M['test_cases']; assert len(hold)==4
manifest=dict(asr=aid,dev_seed=1,hold_seed=3,frozen_seed=0,dev=[{k:v for k,v in c.items() if k!='clean'} for c in cs],hold=[{k:v for k,v in c.items() if k!='clean'} for c in hold],candidates=powers,min_noise_db=mins,anchors=anchors,selection='strictly increasing exponent, minimum noise targets; maximize pooled correct words, then among profiles within six words of optimum minimize insertions and maximize capped attenuation',base=BASE)
(P/'manifest.json').write_text(json.dumps(manifest,indent=2))
path=P/'observations.jsonl'; rows=[json.loads(l) for l in path.read_text().splitlines()] if path.exists() else []; done={(r['phase'],r['case'],r['snr'],r['method']) for r in rows}
def score(phase,c,snr,seed,method,power,s,n,a=None):
 k=(phase,c['id'],snr,method)
 if k in done:return
 o=c['offset'];ps,pn=(s,n) if power==0 else apply(s,n,{**BASE,'power':power},a)
 wave=np.ascontiguousarray((ps+pn)[o:],dtype='<f4');key=digest(wave.tobytes()+json.dumps([aid,c['ref'],'word-regex-v1'],sort_keys=True).encode());hit=key in cache.rows
 if phase=='frozen' and method=='raw':assert hit
 r=cache.score(wave,c['ref']);row=dict(phase=phase,case=c['id'],speaker=c['speaker'],seed=seed,snr=snr,method=method,power=power,hit=hit,noise_att_db=atten(n[o:],pn[o:]),speech_att_db=atten(s[o:],ps[o:]),**r);rows.append(row);done.add(k)
 with path.open('a') as f:f.write(json.dumps(row)+'\n')
 print(phase,snr,c['speaker'],method,'hit',hit,'correct',r['N']-r['S']-r['D'],flush=True)
def summaries():
 out=[]
 for phase in sorted(set(r['phase'] for r in rows)):
  for r in pooled([r for r in rows if r['phase']==phase]):out.append(dict(phase=phase,**r))
 with (P/'summary.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=out[0].keys());w.writeheader();w.writerows(out)
 return out
for snr in snrs:
 for c in cs:
  s,n=mixture(c,snr,1);a=analyze(s,n,256)
  score('dev',c,snr,1,'raw',0,s,n,a)
  for p in powers[snr]:score('dev',c,snr,1,f'p{p}',p,s,n,a)
 summaries()
dev=[r for r in summaries() if r['phase']=='dev']; groups=[]
for snr in snrs:
 g=[r for r in dev if r['snr']==snr and r['method']!='raw' and r['noise_att_db']>=mins[snr]]
 if not g:g=[max((r for r in dev if r['snr']==snr and r['method']!='raw'),key=lambda x:x['noise_att_db'])]
 groups.append(g)
combos=[v for v in itertools.product(*groups) if all(float(a['method'][1:])<float(b['method'][1:]) for a,b in zip(v,v[1:]))];assert combos
correct=lambda v:sum(x['N']-x['S']-x['D'] for x in v)
best=max(map(correct,combos)); chosen=min((v for v in combos if correct(v)>=best-6),key=lambda v:(sum(x['I'] for x in v),-sum(min(x['noise_att_db'],12) for x in v),-correct(v)))
ps=[float(r['method'][1:]) for r in chosen]; profile=np.interp(np.arange(1,16),anchors,ps).tolist(); print('SELECTED',ps,profile,flush=True)
(P/'profile.json').write_text(json.dumps(dict(anchor_snrs=snrs,anchor_levels=anchors,anchor_powers=ps,levels=[dict(level=i+1,power=p) for i,p in enumerate(profile)],selected_dev=chosen,best_correct=best,chosen_correct=correct(chosen)),indent=2))
for snr in snrs+[12.5,7.5,2.5,-2.5,-7.5]:
 level=min(old,key=lambda q:abs(q['calibration_snr']-snr))['level'];p=profile[level-1]
 for c in frozen:
  s,n=mixture(c,snr,0);a=analyze(s,n,256)
  for name,v in [('raw',0),('previous',old[level-1]['power']),('revised',p)]:score('frozen',c,snr,0,name,v,s,n,a)
  if snr in snrs:
   for delta in [-1,1]:
    if 1<=level+delta<=15:score('frozen',c,snr,0,'neighbor'+str(delta),profile[level+delta-1],s,n,a)
 summaries()
for snr in snrs+[12.5,7.5,2.5,-2.5,-7.5]:
 level=min(old,key=lambda q:abs(q['calibration_snr']-snr))['level'];p=profile[level-1]
 for c in hold:
  s,n=mixture(c,snr,3);a=analyze(s,n,256)
  for name,v in [('raw',0),('revised',p),('previous',old[level-1]['power'])]:score('holdout',c,snr,3,name,v,s,n,a)
 summaries()
print('DONE',len(rows),flush=True)
