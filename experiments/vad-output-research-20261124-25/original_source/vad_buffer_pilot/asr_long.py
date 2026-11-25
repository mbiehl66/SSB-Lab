import run_asr_pilot as p
import reproduce as r
from sweep import control
import numpy as np, scipy.signal as sig, pathlib, json, concurrent.futures as cf
ROOT=r.ROOT

def task(task):
 s,n,snr=task;dest=ROOT/'asr_long_rows'/f'{s}_{n}_{snr}.json'; mix,meta=p.mix_for(s,n,snr);r.enh.reset();y=r.enh.process(np.pad(mix,(0,800)),8000);y=np.pad(y,(80,0))[:len(mix)];d=dict(np.load(ROOT/'previous'/f'{s}_{n}_{snr}.npz'));g=control(d['q'],.5,500,1000,10);g=np.interp(np.arange(len(y))/8000,d['t']-.01,g,left=g[0],right=g[-1]);out=y*g;rows=[]
 for a,b,f in zip(meta['starts'],meta['ends'],meta['files']):
  wav=sig.resample_poly(out[max(0,a+400-800):min(len(out),b+400+800)],2,1).astype(np.float32);seg,_=p.model.transcribe(wav,language='en',beam_size=1,vad_filter=False,condition_on_previous_text=False,temperature=0.,max_new_tokens=100);hyp=' '.join(v.text for v in seg);ref=p.refs[pathlib.Path(f).stem];rows.append(dict(speaker=s,noise=n,snr=snr,engine='DPDF',buffer_ms=1000,depth_db=10,ref=ref,hyp=hyp,words=len(p.words(ref)),errors=p.edits(p.words(ref),p.words(hyp))))
 dest.write_text(json.dumps(rows));return str(dest)
if __name__=='__main__':
 (ROOT/'asr_long_rows').mkdir(exist_ok=True)
 with cf.ProcessPoolExecutor(max_workers=2,initializer=p.asr_init) as ex:
  for a in ex.map(task,[(s,n,-5) for n in ['gaussian','furnace','solar'] for s in ['61','121']]):print(a,flush=True)
