import json,os,sys,time
from pathlib import Path
import numpy as np, soundfile as sf, scipy
from scipy import signal as sig
from faster_whisper import WhisperModel
from eval_lib import *
from optimize import apply, atten, CONFIGS, writecsv, cases_manifest
P=Path(__file__).parent
sel=json.loads((P/'selection.json').read_text());old=json.loads((P/'next_nr/manifest.json').read_text());aid=old['asr'];mp=Path('/tmp/nr_whisper');assert digest((mp/'model.bin').read_bytes())==aid['model_sha256'];assert digest((mp/'tokenizer.json').read_bytes())==aid['tokenizer_sha256']
model=WhisperModel(str(mp),device='cpu',compute_type='int8',cpu_threads=3,local_files_only=True)
def transcribe(a):
 seg,_=model.transcribe(sig.resample_poly(a,2,1),language='en',beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False);return ' '.join(s.text for s in seg)
cache=Cache(P/'cache.jsonl',aid,transcribe)
for f in [P/'conv_eval/asr_cache.jsonl',P/'next_nr/new_cache.jsonl']:
 for l in f.read_text().splitlines():
  r=json.loads(l);cache.rows.setdefault(r['key'],r)
raws=[json.loads(l) for l in (P/'conv_eval/observations.jsonl').read_text().splitlines() if json.loads(l)['method']=='NR off'];rawkeys={(r['case'],r['snr']):r['key'] for r in raws}
alltest=build_cases('/mnt/data','test',8);test=alltest[:4];fresh=alltest[4:];assert cases_manifest(test)==old['cases']
for c in test:
 for snr in SNR_LIST:
  s,n=mixture(c,snr);key=digest(np.ascontiguousarray((s+n)[c['offset']:],dtype='<f4').tobytes()+json.dumps([aid,c['ref'],'word-regex-v1'],sort_keys=True).encode());assert key==rawkeys[c['id'],snr] and key in cache.rows
snow,sr=sf.read('/tmp/nr_hf/snow.wav',dtype='float32');snow=bandpass(snow);snow=snow[8000:-8000];assert sr==8000
# Repeat with crossfade to avoid hard joins; not claimed to be speech-free or generic HF noise.
def recorded(c,snr,seed):
 s=c['clean'];o=c['offset'];rng=np.random.default_rng(int(digest(f"snow:{c['id']}:{seed}".encode())[:16],16));n=np.roll(snow,int(rng.integers(len(snow))));fade=800;w=np.linspace(0,1,fade,dtype=np.float32);buf=n.copy()
 while len(buf)<len(s):buf=np.concatenate((buf[:-fade],buf[-fade:]*(1-w)+n[:fade]*w,n[fade:]))
 n=buf[:len(s)].copy();n*=np.sqrt(np.mean(s[o:]**2)/(np.mean(n[o:]**2)+1e-20))*10**(-snr/20);return s,n
manifest=dict(frozen_cases=cases_manifest(test),fresh_cases=cases_manifest(fresh),asr=aid,scipy=scipy.__version__,numpy=np.__version__,frozen_seed=0,fresh_seed=2,recorded_seed=3,recorded_source='RFI Samples.zip / RFI caused by snow static.mp4',recorded_decoded_sha256=digest(Path('/tmp/nr_hf/snow.wav').read_bytes()),selection=sel,notes='Profile uses known input SNR to calibrate settings, not automatic SNR estimation. No physical radio measurements.')
(P/'manifest.json').write_text(json.dumps(manifest,indent=2))
path=P/'observations.jsonl';rows=[json.loads(l) for l in path.read_text().splitlines()] if path.exists() else [];done={(r['dataset'],r['case'],r['snr'],r['method']) for r in rows}
def nr5(s,n):
 x=s+n;w=np.zeros(48);xp=np.pad(x.astype(float),(55,0));sp=np.pad(s.astype(float),(55,0));npad=np.pad(n.astype(float),(55,0));y=np.zeros(len(x));ps=np.zeros(len(x));pn=np.zeros(len(x))
 for j in range(len(x)):
  u=xp[j:j+48][::-1];p=np.dot(w,u);ps[j]=.5*s[j]+.5*np.dot(w,sp[j:j+48][::-1]);pn[j]=.5*n[j]+.5*np.dot(w,npad[j:j+48][::-1]);e=x[j]-p;w=.99995*w+.16*e*u;y[j]=.5*x[j]+.5*p
 err=float(np.max(np.abs(y-ps-pn)))
 if not np.all(np.isfinite(y)) or err>=1e-5:raise FloatingPointError(f"component sum error={err}, max output={np.max(np.abs(y))}, max weights={np.max(np.abs(w))}")
 return y.astype(np.float32),ps,pn
# Test both candidates on frozen cases, then assess the selected profile and prior strong on new speakers and snow-static.
phase=sys.argv[1] if len(sys.argv)>1 else 'frozen'
sets={'frozen':(test,SNR_LIST,0,mixture,['fixed','profile']), 'fresh':(fresh,[-5,0,5],2,mixture,['NR off','strong','profile','fixed','NR5-like']), 'snow':(fresh[:2],[-5,0,5],3,recorded,['NR off','strong','profile','fixed','NR5-like'])}
cs,snrs,seed,mix,methods=sets[phase];t=time.time()
for c in cs:
 o=c['offset']
 for snr in snrs:
  s,n=mix(c,snr,seed)
  for m in methods:
   if (phase,c['id'],snr,m) in done:continue
   conf=sel['fixed'] if m=='fixed' else sel['profile'][str(snr)] if m=='profile' else 'strong'; ps,pn=(s,n) if m=='NR off' else apply(s,n,CONFIGS[conf]) if m!='NR5-like' else (None,None)
   if m=='NR5-like':
    try:y,ps,pn=nr5(s,n);conf='48tap-8delay-0.16mu-0.5dry'
    except FloatingPointError as exc:
     fail=dict(dataset=phase,case=c['id'],snr=snr,method=m,error=str(exc));print('FAILED',fail,flush=True)
     with (P/'failures.jsonl').open('a') as f:f.write(json.dumps(fail)+'\n')
     continue
   else:y=ps+pn
   a=np.ascontiguousarray(y[o:],dtype='<f4');key=digest(a.tobytes()+json.dumps([aid,c['ref'],'word-regex-v1'],sort_keys=True).encode());hit=key in cache.rows;r=cache.score(a,c['ref']);row=dict(dataset=phase,case=c['id'],speaker=c['speaker'],snr=snr,seed=seed,method=m,config=conf if m!='NR off' else 'none',cache_hit=hit,noise_att_db=atten(n[o:],pn[o:]),speech_att_db=atten(s[o:],ps[o:]),**r);rows.append(row)
   with path.open('a') as f:f.write(json.dumps(row)+'\n')
   out=[]
   for phase1 in sorted(set(r['dataset'] for r in rows)):
    for q in pooled([r for r in rows if r['dataset']==phase1]):out.append(dict(dataset=phase1,**q))
   writecsv('summary.csv',out)
  print(phase,c['speaker'],snr,len(rows),round(time.time()-t,1),flush=True)
