from pathlib import Path
import sys,itertools,os
P=Path(__file__).resolve().parent;sys.path.insert(0,'/mnt/data/hybrid_anchor/prior')
from eval_lib import *
from psd import estimate,features,apply,atten
from fresh_cases import fresh_cases
import scipy,faster_whisper,ctranslate2
A=Path('/mnt/data/hybrid_anchor');ref=json.loads((A/'profile.json').read_text())['levels'];old=json.loads((A/'prior/previous_profile.json').read_text())['levels'];aid=json.loads((A/'manifest.json').read_text())['asr'];mp=Path('/tmp/nr_asr')
assert digest((mp/'model.bin').read_bytes())==aid['model_sha256'] and digest((mp/'tokenizer.json').read_bytes())==aid['tokenizer_sha256'];assert faster_whisper.__version__==aid['faster_whisper'] and ctranslate2.__version__==aid['ctranslate2']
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
print('cache',len(cache.rows),flush=True)
# Development recordings distinct from validation recordings; speech speakers distinct as well.
dev=build_cases('/mnt/data','dev',8)[4:8];test=build_cases('/mnt/data','test',24);fresh=fresh_cases({c['speaker'] for c in test}|{'1089','1188','1320','1580','2094','2300','237','3575'})
inv=json.loads((P/'inventory.json').read_text());sources={'dev':[0,5,8,0],'hold':[6,7,9,6]};noises={i:bandpass(np.load(P/f'noise_{i}.npy')) for i in set(sources['dev']+sources['hold'])}
weights={-10:.10,-5:.325,0:.325,5:.20,10:.05};mapping={15:1,12.5:2,10:4,7.5:5,5:7,2.5:8,0:9,-2.5:11,-5:12,-7.5:14,-10:15}
# Candidate exponents at key upper positions; exact existing exponents included.
levels=[8,9,11,12,14,15];snrs=[2.5,0,-2.5,-5,-7.5,-10];cand=[[.8,ref[7]['power'],1.2],[1.05,1.25,1.5],[old[10]['power'],1.5,ref[10]['power']],[old[11]['power'],1.8,2.0],[old[13]['power'],ref[13]['power'],2.3],[1.8,2.2,2.6]]
manifest={'asr':aid,'numpy':np.__version__,'scipy':scipy.__version__,'weights':weights,'mapping':mapping,'candidate_levels':levels,'candidate_snr':snrs,'candidates':cand,'sources':{k:[dict(index=i,**inv[i],noise_sha256=digest(noises[i].tobytes())) for i in v] for k,v in sources.items()},'speech':{k:[{a:b for a,b in c.items() if a!='clean'} for c in v] for k,v in [('dev',dev),('hold',fresh)]},'source_note':'VAD-negative contiguous 22-s recorded intervals, not human verified; mono decode, 8 kHz, 300–3100 Hz. One source per speech case, fixed across SNR; recording-disjoint development and holdout, one source repeated in each. RFI files are interference, not ordinary thermal noise. Source filenames and hashes in inventory.'}
(P/'manifest.json').write_text(json.dumps(manifest,indent=2));path=P/'observations.jsonl';rows=[json.loads(l) for l in path.read_text().splitlines()] if path.exists() else [];done={(r['phase'],r['case'],r['snr'],r['method']) for r in rows}
def writecsv(path,rs):
 with path.open('w') as f:w=csv.DictWriter(f,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
def summary():
 rs=[]
 for ph in sorted(set(r['phase'] for r in rows)):
  rs.extend(dict(phase=ph,**q) for q in pooled([r for r in rows if r['phase']==ph]))
 if rs:writecsv(P/'summary.csv',rs)
def mix(c,snr,idx):
 s=c['clean'];o=c['offset'];n=noises[idx][:len(s)].copy();assert len(n)==len(s);n*=np.sqrt(np.mean(s[o:]**2)/(np.mean(n[o:]**2)+1e-20))*10**(-snr/20);return s,n

def evaluate(ph,cs,sourceids,ss,spec):
 for snr in ss:
  for c,idx in zip(cs,sourceids):
   s,n=mix(c,snr,idx);o=c['offset'];zs,zn,p=features(s,n);ds=estimate(p,kind='hybrid',blocks=6,scale=2.5,threshold=2.5)
   for name,cfg in spec(snr):
    key=(ph,c['id'],snr,name)
    if key in done:continue
    ps,pn=(s,n) if cfg is None else apply(s,n,cfg,(zs,zn,p,ds));wave=np.ascontiguousarray((ps+pn)[o:],dtype='<f4');ck=digest(wave.tobytes()+json.dumps([aid,c['ref'],'word-regex-v1'],sort_keys=True).encode());hit=ck in cache.rows;r=cache.score(wave,c['ref']);row=dict(phase=ph,case=c['id'],speaker=c['speaker'],source_index=idx,snr=snr,method=name,power=cfg['power'] if cfg else 0,level=cfg['level'] if cfg else 0,noise_att_db=atten(n[o:],pn[o:]),speech_att_db=atten(s[o:],ps[o:]),cache_hit=hit,**r);rows.append(row);done.add(key)
    with path.open('a') as f:f.write(json.dumps(row)+'\n')
    print(len(rows),ph,snr,c['speaker'],name,hit,r['N']-r['S']-r['D'],flush=True)
  summary()
def spec(snr):
 i=snrs.index(snr);cfg=ref[levels[i]-1];return [(f'p{j}',dict(cfg,power=v)) for j,v in enumerate(cand[i])]+[('ref',cfg)]
evaluate('dev',dev,sources['dev'],snrs,spec)
rmap={(q['snr'],q['method']):q for q in pooled([r for r in rows if r['phase']=='dev'])}
# Preserve level 7 and monotonic spacing; at scored midpoint conditions prohibit WRR regressions on development set. Anchor objective uses historical weights exactly; constant positive-SNR anchors omitted from search.
options=[]
for comb in itertools.product(range(3),repeat=len(levels)):
 p=[cand[i][j] for i,j in enumerate(comb)]
 if min(np.diff([ref[6]['power']]+p))<.05-1e-9:continue
 qs=[rmap[(snr,f'p{j}')] for snr,j in zip(snrs,comb)]
 if any(q['noise_att_db']<rmap[(snr,'ref')]['noise_att_db']-1.5 for snr,q in zip(snrs,qs)):continue
 if any(q['WRR']<rmap[(snr,'ref')]['WRR']-1e-9 for snr,q in zip(snrs,qs) if snr not in weights):continue
 score=sum(weights.get(snr,0)*q['WRR'] for snr,q in zip(snrs,qs));mid=sum(q['WRR'] for snr,q in zip(snrs,qs) if snr not in weights);wer=sum(weights.get(snr,0)*q['WER'] for snr,q in zip(snrs,qs));noise=sum(weights.get(snr,0)*q['noise_att_db'] for snr,q in zip(snrs,qs));options.append((score,mid,-wer,noise,comb,p))
assert options;best=max(options);p=best[-1];new=[dict(c,power=float(np.interp(c['level'],list(range(1,8))+levels,[x['power'] for x in ref[:7]]+p))) for c in ref];(P/'profile.json').write_text(json.dumps(dict(status='candidate only',levels=new,selected_powers=p,feasible=len(options),selection_score=best[:4],constraints='min 0.05 exponent spacing between searched positions; midpoint dev WRR no decline; at most 1.5 dB loss of noise attenuation vs current reference; maximize weighted WRR anchor contribution; midpoint WRR, weighted WER, weighted noise attenuation tie breakers'),indent=2));print('SELECTED',best,'feasible',len(options),flush=True)
# Independent validation, including all weighted anchors and upper midpoints. Lower +15/12.5/7.5 unchanged by design.
def holdspec(snr):
 i=mapping[snr]-1;return [('raw',None),('ref',ref[i]),('candidate',new[i])]
evaluate('hold',fresh,sources['hold'],[0,-2.5,-5,-7.5,-10,5,10],holdspec)
# acoustic dial checks at 0 dB on development and validation, with identical noise waveform per case
ac=[]
for ph,cs in [('dev',dev),('hold',fresh)]:
 for c,idx in zip(cs,sources[ph]):
  s,n=mix(c,0,idx);o=c['offset'];zs,zn,p=features(s,n);ds=estimate(p,kind='hybrid',blocks=6,scale=2.5,threshold=2.5)
  for nm,prof in [('ref',ref),('candidate',new)]:
   for cfg in prof:
    ps,pn=apply(s,n,cfg,(zs,zn,p,ds));ac.append(dict(phase=ph,case=c['id'],source_index=idx,method=nm,level=cfg['level'],power=cfg['power'],noise_att_db=atten(n[o:],pn[o:]),speech_att_db=atten(s[o:],ps[o:])))
writecsv(P/'dial_acoustic.csv',ac);print('DONE',len(rows),len(ac),flush=True)
