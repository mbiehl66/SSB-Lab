import os,json,csv,time,sys
from pathlib import Path
import numpy as np, torch
from scipy import signal as sig
from faster_whisper import WhisperModel
from eval_lib import *
from screen import filt,atten
from train_compact import Compact,stft,inverse,H
P=Path(__file__).parent;torch.set_num_threads(1)
M=json.loads((P/'manifest.json').read_text());asr_id=M['asr'];mp=Path('/tmp/ssb_asr')
assert digest((mp/'model.bin').read_bytes())==asr_id['model_sha256'];assert digest((mp/'tokenizer.json').read_bytes())==asr_id['tokenizer_sha256']
model=WhisperModel(str(mp),device='cpu',compute_type='int8',cpu_threads=3,local_files_only=True)
def transcribe(a):
 seg,_=model.transcribe(sig.resample_poly(a,2,1),language='en',beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False);return ' '.join(s.text for s in seg)
cache=Cache(P/'new_cache.jsonl',asr_id,transcribe)
for l in (P.parent/'conv_eval'/'asr_cache.jsonl').read_text().splitlines():
 r=json.loads(l);cache.rows[r['key']]=r
cases=build_cases('/mnt/data');assert [{k:v for k,v in c.items() if k!='clean'} for c in cases]==M['cases']
raws=[json.loads(l) for l in (P.parent/'conv_eval'/'observations.jsonl').read_text().splitlines() if json.loads(l)['method']=='NR off'];rawkeys={(r['case'],r['snr']):r['key'] for r in raws}
for c in cases:
 for snr in SNR_LIST:
  s,n=mixture(c,snr);key=digest(np.ascontiguousarray((s+n)[c['offset']:],dtype='<f4').tobytes()+json.dumps([asr_id,c['ref'],'word-regex-v1'],sort_keys=True).encode());assert key==rawkeys[c['id'],snr] and key in cache.rows
print('24 raw cache keys verified',flush=True)
@torch.no_grad()
def separate(m,s,n):
 def st(a):return stft(torch.from_numpy(np.pad(a,(H,H+(-len(a))%H))[None]))
 zs,zn=st(s),st(n);coeff=m.coefficients(zs+zn)
 def ap(z):return inverse(m.apply(z,*coeff),len(s)+2*H+(-len(s))%H)[0,H:H+len(s)].numpy()
 return ap(zs),ap(zn)
# Select neural wet mix on development speakers only using acoustic measurements.
dev=build_cases('/mnt/data','dev',4);models={};rows_dev=[];meta={}
for width in [48,32]:
 cp=P/f'compact_{width}.pt'; ck=torch.load(cp,weights_only=False);m=Compact(ck['width'],ck['ch']);m.load_state_dict(ck['state']);m.eval();models[width]=m;meta[str(width)]={k:v for k,v in ck.items() if k!='state'};meta[str(width)]['sha256']=digest(cp.read_bytes())
 for c in dev:
  o=c['offset']
  for snr in [-5,0,5]:
   s,n=mixture(c,snr);ps,pn=separate(m,s,n)
   for wet in [.5,.6,.7,.8,.9,1.]:
    rows_dev.append(dict(case=c['id'],snr=snr,width=width,wet=wet,noise_att_db=atten(n[o:],((1-wet)*n+wet*pn)[o:]),speech_att_db=atten(s[o:],((1-wet)*s+wet*ps)[o:])))
with (P/'neural_acoustic_dev.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=rows_dev[0].keys());w.writeheader();w.writerows(rows_dev)
sel=[]
for width in models:
 for wet in [.5,.6,.7,.8,.9,1.]:
  rs=[r for r in rows_dev if r['width']==width and r['wet']==wet];na=float(np.mean([r['noise_att_db'] for r in rs]));sa=float(np.mean([r['speech_att_db'] for r in rs]));sel.append(dict(width=width,wet=wet,noise=na,speech=sa))
print('neural acoustic screen',sel,flush=True)
# select lowest speech attenuation among candidates with mean noise attenuation >= 8 dB; otherwise nearest 8.
chosen=min(sel,key=lambda a:(max(0,8-a['noise']),a['speech']+max(0,a['noise']-10)))
print('chosen',chosen,flush=True)
(P/'selection.json').write_text(json.dumps(dict(neural=meta,acoustic=sel,chosen=chosen,conventional=['soft-1.5-N256','soft-1.0-N256']),indent=2))
width=chosen['width'];wet=chosen['wet'];m=models[width]
def neural(s,n):
 ps,pn=separate(m,s,n);return (1-wet)*s+wet*ps,(1-wet)*n+wet*pn
methods=[('SoftMask-256-p1.5',lambda s,n:filt(s,n,'soft',1.5,256)),('SoftMask-256-p1',lambda s,n:filt(s,n,'soft',1.,256)),(f'Compact-{width}-wet{wet}',neural)]
path=P/'observations.jsonl';rows=[json.loads(l) for l in path.read_text().splitlines()] if path.exists() else [];done={(r['case'],r['snr'],r['method']) for r in rows}
# Complete each candidate before beginning the next to retain a balanced result if interrupted.
for method,fn in methods:
 for c in cases:
  o=c['offset']
  for snr in SNR_LIST:
   if (c['id'],snr,method) in done:continue
   s,n=mixture(c,snr);ps,pn=fn(s,n);r=cache.score((ps+pn)[o:],c['ref']);row=dict(case=c['id'],speaker=c['speaker'],snr=snr,method=method,noise_att_db=atten(n[o:],pn[o:]),speech_att_db=atten(s[o:],ps[o:]),**r);rows.append(row)
   with path.open('a') as f:f.write(json.dumps(row)+'\n')
   summary=pooled(raws+rows)
   with (P/'summary.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=summary[0].keys());w.writeheader();w.writerows(summary)
   print(len(rows),method,c['id'],snr,r['N'],r['S'],r['D'],r['I'],round(row['noise_att_db'],2),flush=True)
