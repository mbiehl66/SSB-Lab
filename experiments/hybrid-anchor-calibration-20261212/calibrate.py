import sys,itertools,os
from pathlib import Path
P=Path(__file__).resolve().parent;sys.path.insert(0,str(P/'prior'))
from eval_lib import *
from psd import estimate,features,apply,atten
from fresh_cases import fresh_cases
from run import make
import scipy,faster_whisper,ctranslate2
old=json.loads((P/'prior/previous_profile.json').read_text())['levels'];aid=json.loads((P/'prior/prior_manifest.json').read_text())['asr'];mp=Path('/tmp/nr_asr')
assert digest((mp/'model.bin').read_bytes())==aid['model_sha256'];assert digest((mp/'tokenizer.json').read_bytes())==aid['tokenizer_sha256'];assert faster_whisper.__version__==aid['faster_whisper'] and ctranslate2.__version__==aid['ctranslate2']
model=faster_whisper.WhisperModel(str(mp),device='cpu',compute_type='int8',cpu_threads=3,local_files_only=True)
def transcribe(a):
 seg,_=model.transcribe(sig.resample_poly(a,2,1),language='en',beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False);return ' '.join(s.text for s in seg)
cache=Cache(P/'new_cache.jsonl',aid,transcribe)
for zp in Path('/mnt/data').glob('SSB_*.zip'):
 if not any(k in zp.name for k in ['calibration','optimization','compact','conventional_matched','refinement','upper_range','PSD_estimators','hybrid_manual']):continue
 with zipfile.ZipFile(zp) as z:
  for name in z.namelist():
   if name.endswith(('cache.jsonl','observations.jsonl')):
    for line in z.read(name).decode().splitlines():
     r=json.loads(line)
     if all(k in r for k in ['key','hyp','N','S','D','I']):cache.rows.setdefault(r['key'],{k:r[k] for k in ['key','hyp','N','S','D','I']})
print('cache loaded',len(cache.rows),flush=True)
anchors=[15,10,5,0,-5,-10];levels=[1,4,7,9,12,15];candidates=[[.10,.15,.30],[.30,old[3]['power'],.55],[.55,.8,1.05],[.8,1.05,1.5],[1.2,old[11]['power'],1.8],[1.8,2.2,2.6]]
midpoints=[12.5,7.5,2.5,-2.5,-7.5];midlevels=[2,5,8,11,14]
dev=build_cases('/mnt/data','dev',8)[4:8];test=build_cases('/mnt/data','test',24);frozen=test[:4]
fresh=fresh_cases({c['speaker'] for c in test}|{'1089','1188','1320','1580'})
manifest=dict(asr=aid,numpy=np.__version__,scipy=scipy.__version__,anchors=anchors,levels=levels,candidates=candidates,midpoints=midpoints,midlevels=midlevels,dev_seed=12,frozen_seed=0,fresh_seed=13,dev=[{k:v for k,v in c.items() if k!='clean'} for c in dev],frozen=[{k:v for k,v in c.items() if k!='clean'} for c in frozen],fresh=[{k:v for k,v in c.items() if k!='clean'} for c in fresh],selection='Stationary Gaussian development: maximize correct words subject to strictly increasing anchor exponents (>=0.15 increment) and no >2 dB attenuation loss vs unchanged hybrid at each anchor (+15: >=1 dB). Tie-break fewer errors, then higher attenuation. Interpolate integer dial positions. Validate without retuning.')
(P/'manifest.json').write_text(json.dumps(manifest,indent=2));path=P/'observations.jsonl';rows=[json.loads(l) for l in path.read_text().splitlines()] if path.exists() else [];done={(r['phase'],r['case'],r['snr'],r['method']) for r in rows}
def summary():
 out=[]
 for phase in sorted(set(r['phase'] for r in rows)):
  for q in pooled([r for r in rows if r['phase']==phase]):out.append(dict(phase=phase,**q))
 if out:
  with (P/'summary.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=out[0].keys());w.writeheader();w.writerows(out)
def evaluate(phase,cs,snrs,seed,spec,mode='stationary'):
 for snr in snrs:
  for c in cs:
   s,n,_,_=make(c,snr,seed,mode);o=c['offset'];zs,zn,p=features(s,n);ds={}
   for name,kind,cfg in spec(snr):
    key=(phase,c['id'],snr,name)
    if key in done:continue
    if kind=='raw':ps,pn=s,n
    else:
     if kind not in ds:ds[kind]=estimate(p,kind='baseline') if kind=='legacy' else estimate(p,kind='hybrid',blocks=6,scale=2.5,threshold=2.5)
     ps,pn=apply(s,n,cfg,(zs,zn,p,ds[kind]))
    wave=np.ascontiguousarray((ps+pn)[o:],dtype='<f4');ck=digest(wave.tobytes()+json.dumps([aid,c['ref'],'word-regex-v1'],sort_keys=True).encode());hit=ck in cache.rows
    r=cache.score(wave,c['ref']);row=dict(phase=phase,case=c['id'],speaker=c['speaker'],snr=snr,seed=seed,mode=mode,method=name,power=cfg['power'] if cfg else 0,level=cfg['level'] if cfg else 0,noise_att_db=atten(n[o:],pn[o:]),speech_att_db=atten(s[o:],ps[o:]),cache_hit=hit,**r);rows.append(row);done.add(key)
    with path.open('a') as f:f.write(json.dumps(row)+'\n')
    print(len(rows),phase,snr,c['speaker'],name,hit,r['N']-r['S']-r['D'],flush=True)
  summary()
def devspec(snr):
 i=anchors.index(snr);cfg=old[levels[i]-1];return [('raw','raw',None)]+[(f'p{j}','hybrid',dict(cfg,power=v)) for j,v in enumerate(candidates[i])]
evaluate('dev',dev,anchors,12,devspec)
rmap={(q['snr'],q['method']):q for q in pooled([r for r in rows if r['phase']=='dev'])};valid=[]
for combo in itertools.product(range(3),repeat=6):
 powers=[candidates[i][j] for i,j in enumerate(combo)]
 if min(np.diff(powers))<.15-1e-10:continue
 qs=[rmap[(snr,f'p{j}')] for snr,j in zip(anchors,combo)]
 if any(q['noise_att_db']<(1 if i==0 else rmap[(snr,'p1')]['noise_att_db']-2) for i,(snr,q) in enumerate(zip(anchors,qs))):continue
 valid.append((sum(q['N']-q['S']-q['D'] for q in qs),-sum(q['S']+q['D']+q['I'] for q in qs),sum(q['noise_att_db'] for q in qs),combo,powers))
assert valid
best=max(valid);powers=best[-1];new=[dict(c,power=float(np.interp(c['level'],levels,powers))) for c in old]
(P/'profile.json').write_text(json.dumps(dict(status='candidate; no firmware changes',anchors=anchors,anchor_levels=levels,anchor_powers=powers,selection_score=list(best[:3]),levels=new),indent=2));print('SELECTED',best,flush=True)
mapping=dict(zip(anchors+midpoints,levels+midlevels))
def spec(snr):
 i=mapping[snr]-1;return [('raw','raw',None),('legacy-old','legacy',old[i]),('hybrid-old','hybrid',old[i]),('hybrid-new','hybrid',new[i])]
def freshspec(snr):return [x for x in spec(snr) if x[0]!='legacy-old']
# Complete independent anchors before historical comparisons and midpoint tests.
evaluate('fresh',fresh,anchors,13,freshspec)
evaluate('frozen',frozen,sorted(anchors+midpoints,reverse=True),0,spec)
evaluate('fresh',fresh,midpoints,13,freshspec)
a=[]
for c in dev:
 s,n=mixture(c,0,12);o=c['offset'];zs,zn,p=features(s,n);d=estimate(p,kind='hybrid',blocks=6,scale=2.5,threshold=2.5)
 for nm,profile in [('old',old),('new',new)]:
  for cfg in profile:
   ps,pn=apply(s,n,cfg,(zs,zn,p,d));a.append(dict(case=c['id'],method=nm,level=cfg['level'],power=cfg['power'],noise_att_db=atten(n[o:],pn[o:]),speech_att_db=atten(s[o:],ps[o:])))
with (P/'dial_acoustic.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=a[0]);w.writeheader();w.writerows(a)
print('DONE',len(rows),flush=True)
