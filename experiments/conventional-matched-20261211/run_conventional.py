"""Local-only matched evaluation; archived version of the completed run."""
import os, json, csv, sys
from pathlib import Path
import numpy as np
from scipy import signal as sig
from faster_whisper import WhisperModel
P=Path(__file__).resolve().parent
LIB=P.parents[1]/'evaluation'/'ssb-v1'
sys.path.insert(0,str(LIB))
from eval_lib import *
from broadband_chain import run_chain
manifest=json.loads((LIB/'protocol.json').read_text()); asr_id=manifest['asr']
modelpath=Path(os.environ['SSB_ASR_MODEL'])
assert digest((modelpath/'model.bin').read_bytes())==asr_id['model_sha256']
assert digest((modelpath/'tokenizer.json').read_bytes())==asr_id['tokenizer_sha256']
model=WhisperModel(str(modelpath),device='cpu',compute_type='int8',cpu_threads=3,local_files_only=True)
def transcribe(a):
    segments,_=model.transcribe(sig.resample_poly(a,2,1),language='en',beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False)
    return ' '.join(s.text for s in segments)
cache=Cache(P/'local_cache.jsonl',asr_id,transcribe)
for file in [LIB/'baseline_cache.jsonl',P/'asr_cache_processed.jsonl']:
    for line in file.read_text().splitlines():
        r=json.loads(line);cache.rows[r['key']]=r
cases=build_cases(os.environ.get('SSB_DATA_ROOT','/mnt/data'))
assert [{k:v for k,v in c.items() if k!='clean'} for c in cases]==manifest['cases']
def attenuation(a,b):return float(10*np.log10((np.mean(a*a)+1e-20)/(np.mean(b*b)+1e-20)))
def spec(s,n,stage):
    x=s+n;y,st=run_chain(x,FS,['spectral','mask','multi'],{k:k==stage for k in ['spectral','mask','multi']},{k:.7 if k==stage else 0. for k in ['spectral','mask','multi']},return_stages=True)
    def stft(a):return sig.stft(a,fs=FS,window='hann',nperseg=1024,noverlap=768,boundary='zeros',padded=True)[2]
    z=stft(x);g=np.divide(st[stage].T,z,out=np.zeros_like(st[stage].T),where=np.abs(z)>0)
    def apply(a):return sig.istft(stft(a)*g,fs=FS,window='hann',nperseg=1024,noverlap=768,input_onesided=True,boundary=True)[1][:len(a)]
    return y,apply(s),apply(n)
def nr(s,n):
    # NR5-like reconstruction, not verified radio implementation.
    x=s+n;w=np.zeros(48);xp=np.pad(x.astype(float),(55,0));sp=np.pad(s.astype(float),(55,0));npad=np.pad(n.astype(float),(55,0));y=np.zeros(len(x));ps=np.zeros(len(x));pn=np.zeros(len(x))
    for j in range(len(x)):
        u=xp[j:j+48][::-1];p=np.dot(w,u);ps[j]=.5*s[j]+.5*np.dot(w,sp[j:j+48][::-1]);pn[j]=.5*n[j]+.5*np.dot(w,npad[j:j+48][::-1]);e=x[j]-p;w=.99995*w+.16*e*u;y[j]=.5*x[j]+.5*p
    return y.astype(np.float32),ps,pn
rows=[]; path=P/'local_observations.jsonl'
if path.exists():rows=[json.loads(l) for l in path.read_text().splitlines()]
done={(r['case'],r['snr'],r['method']) for r in rows}
for c in cases:
    o=c['offset']
    for snr in SNR_LIST:
        s,n=mixture(c,snr)
        a=np.ascontiguousarray((s+n)[o:],dtype='<f4')
        key=digest(a.tobytes()+json.dumps([asr_id,c['ref'],'word-regex-v1'],sort_keys=True).encode())
        assert key in cache.rows, 'Raw cache key mismatch'
        for name,fn in [('NR off',lambda:(s+n,s,n)),('Spectral-70',lambda:spec(s,n,'spectral')),('Mask-70',lambda:spec(s,n,'mask')),('NR5-like 50% dry',lambda:nr(s,n))]:
            if (c['id'],snr,name) in done:continue
            y,ps,pn=fn();assert np.all(np.isfinite(y));assert np.max(np.abs(y-ps-pn))<1e-5
            r=cache.score(y[o:],c['ref']);row=dict(case=c['id'],speaker=c['speaker'],snr=snr,method=name,noise_att_db=attenuation(n[o:],pn[o:]),speech_att_db=attenuation(s[o:],ps[o:]),**r);rows.append(row)
            with path.open('a') as f:f.write(json.dumps(row)+'\n')
            summary=pooled(rows)
            with (P/'local_summary.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=summary[0].keys());w.writeheader();w.writerows(summary)
