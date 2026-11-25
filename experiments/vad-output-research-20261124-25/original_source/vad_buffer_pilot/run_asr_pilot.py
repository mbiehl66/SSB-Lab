import reproduce as r
from sweep import control,evaluate,summarize
from broadband_chain import run_chain
import pathlib,numpy as np, pandas as pd, json, tarfile, io, soundfile as sf, scipy.signal as sig, concurrent.futures as cf
ROOT=r.ROOT
ORDER=['multi','mask','spectral']; STRENGTH={'multi':.10,'mask':.25,'spectral':.50}
def mix_for(s,n,snr):
 x=np.load(ROOT/f'clean_{s}.npy');meta=json.loads((ROOT/f'clean_{s}.json').read_text()); rng=np.random.default_rng(int(s)*10+r.NAMES.index(n));
 if n=='gaussian':noise=r.bp(rng.normal(size=len(x)))
 else:
  a=np.load(ROOT/f'noise_{n}.npy'); a=np.concatenate([a,a[::-1],a]); offset=rng.integers(0,max(1,len(a)-len(x)));noise=a[offset:offset+len(x)].copy()
 mask=np.zeros(len(x),bool)
 for a,b in zip(meta['starts'],meta['ends']):mask[a:b]=True
 noise*=r.rms(x[mask])/r.rms(noise[mask])*10**(-snr/20);return x+noise,meta

def cfprocess(task):
 s,n,snr=task; f=ROOT/'cf_frames'/f'{s}_{n}_{snr}.npz';
 if f.exists():return str(f)
 mix,meta=mix_for(s,n,snr);y=run_chain(sig.resample_poly(mix,2,1),16000,ORDER,{k:True for k in ORDER},STRENGTH);y=sig.resample_poly(y,1,2)[:len(mix)]
 # offline STFT output uses future samples; conservative 64ms delay (1024 samples at 16k) to make output available causally.
 y=np.pad(y,(512,0))[:len(mix)]; d=dict(np.load(ROOT/'previous'/f'{s}_{n}_{snr}.npz'));q=r.prob(y);t=d['t'];outpow=np.array([np.mean(y[max(0,i-r.H):i]**2) for i in np.rint(t*8000).astype(int)]);d.update(q=q,outpow=outpow,lag=512);np.savez_compressed(f,**d)
 return str(f)
def initcf():
 r.init()
def asr_init():
 global model,refs
 r.init();from faster_whisper import WhisperModel
 model=WhisperModel(str(ROOT/'whisper'),device='cpu',compute_type='int8',cpu_threads=1,num_workers=1,local_files_only=True);refs=json.loads((ROOT/'references.json').read_text())
def words(t):
 import re
 return re.findall(r"[a-z0-9']+",t.lower())
def edits(a,b):
 prev=list(range(len(b)+1))
 for i,x in enumerate(a,1):
  row=[i]
  for j,y in enumerate(b,1):row.append(min(prev[j]+1,row[-1]+1,prev[j-1]+(x!=y)))
  prev=row
 return prev[-1]
def asr_task(task):
 s,n,snr=task;path=ROOT/'asr_rows'/f'{s}_{n}_{snr}.json';
 if path.exists():return str(path)
 import time
 while not (ROOT/'cf_frames'/f'{s}_{n}_{snr}.npz').exists():time.sleep(.5)
 mix,meta=mix_for(s,n,snr);r.enh.reset(); y=r.enh.process(np.pad(mix,(0,800)),8000); y=np.pad(y,(80,0))[:len(mix)]; z=run_chain(sig.resample_poly(mix,2,1),16000,ORDER,{k:True for k in ORDER},STRENGTH);z=np.pad(sig.resample_poly(z,1,2),(512,0))[:len(mix)];rows=[]
 for engine,w,lag,d in [('DPDF',y,400,dict(np.load(ROOT/'previous'/f'{s}_{n}_{snr}.npz'))),('CF',z,512,dict(np.load(ROOT/'cf_frames'/f'{s}_{n}_{snr}.npz')))]:
  for buf,depth in [(0,0),(500,10)]:
   g=control(d['q'],.2,500,buf,depth) if depth else np.ones(len(d['q']));g=np.interp(np.arange(len(w))/8000,d['t']-.01,g,left=g[0],right=g[-1]);o=w*g
   for a,b,f in zip(meta['starts'],meta['ends'],meta['files']):
    # matched original speech interval, plus 100ms margins; no independent renormalization
    wav=sig.resample_poly(o[max(0,a+lag-800):min(len(o),b+lag+800)],2,1).astype(np.float32);seg,_=model.transcribe(wav,language='en',beam_size=1,vad_filter=False,condition_on_previous_text=False,temperature=0.,max_new_tokens=100); hyp=' '.join(v.text for v in seg);ref=refs[pathlib.Path(f).stem];rows.append(dict(speaker=s,noise=n,snr=snr,engine=engine,buffer_ms=buf,depth_db=depth,ref=ref,hyp=hyp,words=len(words(ref)),errors=edits(words(ref),words(hyp))))
   path.write_text(json.dumps(rows)) # preserve intermediate results
 return str(path)
if __name__=='__main__':
 import sys
 if sys.argv[1]=='cf':
  if not all((ROOT/f'clean_{s}.npy').exists() for s in r.SPEAKERS):r.prepare()
  (ROOT/'cf_frames').mkdir(exist_ok=True)
  tasks=[(s,n,v) for n in r.NAMES for v in r.SNRS for s in r.SPEAKERS]
  with cf.ProcessPoolExecutor(max_workers=3,initializer=initcf) as ex:
   for a in ex.map(cfprocess,tasks):print(a,flush=True)
  summarize(evaluate(sorted((ROOT/'cf_frames').glob('*.npz'))),'cf')
 elif sys.argv[1]=='asr':
  (ROOT/'asr_rows').mkdir(exist_ok=True)
  refs={}; ids={pathlib.Path(f).stem for s in r.SPEAKERS for f in json.loads((ROOT/f'clean_{s}.json').read_text())['files']}
  with tarfile.open('/mnt/data/test-clean.tar.gz','r|gz') as t:
   for m in t:
    if m.name.endswith('.trans.txt'):
     for line in t.extractfile(m).read().decode().splitlines():
      k,_,v=line.partition(' ')
      if k in ids:refs[k]=v
    if len(refs)==len(ids):break
  assert len(refs)==len(ids);(ROOT/'references.json').write_text(json.dumps(refs))
  tasks=[(s,n,v) for n in r.NAMES for v in [-10,-5,0] for s in ['61','121']]
  with cf.ProcessPoolExecutor(max_workers=2,initializer=asr_init) as ex:
   for a in ex.map(asr_task,tasks):print(a,flush=True)
