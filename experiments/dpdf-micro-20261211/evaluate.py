import csv, json, sys, hashlib, os
from pathlib import Path
import numpy as np, scipy.signal as sig, torch
import torch.nn.functional as F
from faster_whisper import WhisperModel
from train import Micro,stft,inverse,LO,HI,BINS,TAPS,N,H
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]/'evaluation'/'ssb-v1'))
from eval_lib import *
torch.set_num_threads(2)
ckpt=ROOT/'best.pt'
ck=torch.load(ckpt,weights_only=False); model=Micro(); model.load_state_dict(ck['state']); model.eval()
# Apply the same mixture-conditioned complex coefficients to both components.
@torch.no_grad()
def separate(s,n):
    def st(a):return stft(torch.from_numpy(np.pad(a,(H,H+(-len(a))%H))[None]))
    zs,zn=st(s),st(n); z=zs+zn; log=(z[:,:,LO:HI].abs()+1e-4).log(); mean=log.mean(-1,keepdim=True); feat=torch.cat([(log-mean).clamp(-8,8),mean.clamp(-10,4)],-1);h,_=model.rnn1(feat);h,_=model.rnn2(h);q=model.out(h).reshape(*h.shape[:2],BINS,TAPS,2)
    def apply(z):
        z=z[:,:,LO:HI];y=torch.complex(q[...,0,0].sigmoid(),.45*q[...,0,1].tanh())*z
        for k in range(1,TAPS):y+=torch.complex(.45*q[...,k,0].tanh(),.45*q[...,k,1].tanh())*F.pad(z,(0,0,k,0))[:,:z.shape[1]]
        return inverse(F.pad(y,(LO,N//2+1-HI)),len(s)+2*H+(-len(s))%H)[0,H:H+len(s)].numpy()
    return apply(zs),apply(zn)
modelpath=Path(os.environ.get('SSB_ASR_MODEL',str(ROOT/'asr'))); asr=WhisperModel(str(modelpath),device='cpu',compute_type='int8',cpu_threads=3,local_files_only=True)
def transcribe(a):
    segments,_=asr.transcribe(sig.resample_poly(a,2,1),language='en',beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False);return ' '.join(s.text for s in segments)
asr_id={'model_sha256':digest((modelpath/'model.bin').read_bytes()),'tokenizer_sha256':digest((modelpath/'tokenizer.json').read_bytes()),'faster_whisper':'1.2.1','ctranslate2':'4.8.4','beam':2,'temperature':0,'vad':False,'previous_text':False,'sample_rate':16000,'resampling':'scipy resample_poly 2:1','language':'en','compute_type':'int8'}
lib=ROOT.parents[1]/'evaluation'/'ssb-v1'
cache=Cache(Path(os.environ.get('SSB_ASR_CACHE',str(lib/'baseline_cache.jsonl'))),asr_id,transcribe)
cases=build_cases(os.environ.get('SSB_DATA_ROOT','/mnt/data'))
manifest=[{k:v for k,v in c.items() if k!='clean'} for c in cases]
frozen=json.loads((lib/'protocol.json').read_text())
assert manifest==frozen['cases'] and asr_id==frozen['asr'], 'Frozen pilot protocol mismatch'
run_manifest=dict(cases=manifest,snrs=SNR_LIST,seed=0,asr=asr_id,checkpoint_step=ck['step'],checkpoint_sha256=digest(ckpt.read_bytes()))
output=ROOT/'runs'/digest(json.dumps(run_manifest,sort_keys=True).encode())[:16];output.mkdir(parents=True,exist_ok=True)
(output/'manifest.json').write_text(json.dumps(run_manifest,indent=2))
def atten(x,y):return 10*np.log10((np.mean(x*x)+1e-20)/(np.mean(y*y)+1e-20))
rows=[]; target=output/'observations.jsonl'; previous=[json.loads(x) for x in target.read_text().splitlines()] if target.exists() else []; completed={(r['case'],r['snr'],r['method']):r for r in previous};rows=list(previous)
for c in cases:
    o=c['offset']
    for snr in SNR_LIST:
        s,n=mixture(c,snr);p,q=separate(s,n)
        for name,ps,pn in [('NR off',s,n),('Micro',p,q)]:
            key=(c['id'],snr,name)
            if key in completed:continue
            r=cache.score((ps+pn)[o:],c['ref']);row=dict(case=c['id'],speaker=c['speaker'],snr=snr,method=name,noise_att_db=float(atten(n[o:],pn[o:])),speech_att_db=float(atten(s[o:],ps[o:])),**r);rows.append(row)
            with target.open('a') as f:f.write(json.dumps(row)+'\n')
            print(c['id'],snr,name,r['N'],r['S'],r['D'],r['I'],flush=True)
        summary=pooled(rows)
        with (output/'summary.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=summary[0].keys());w.writeheader();w.writerows(summary)
