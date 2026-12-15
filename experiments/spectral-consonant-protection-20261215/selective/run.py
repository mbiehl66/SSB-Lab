import sys,json
from pathlib import Path
import numpy as np
from scipy import signal as sig, ndimage
P=Path(__file__).resolve().parent
for sub in ['low_snr_continue','adaptive_gate','psd_dd']:sys.path.insert(0,str(P.parent/sub))
from fresh import cases
from reproduce import mixture,features,atten,digest,counts
from run_gate import evidence,spectral,inverse
from pilot import adaptive,smoothstep
from experiment import OLD
import faster_whisper
SNRS=[-10,-5,0,5,10,15,-15]; LEVEL=dict(zip(SNRS,[15,12,9,7,4,1,15]))
def protect(p,d,v):
 f=np.arange(p.shape[0])*8000/256; band=smoothstep(f,1000,1400)*(1-smoothstep(f,2850,3150));r=ndimage.uniform_filter1d(p,3,axis=0,mode='nearest')/np.maximum(ndimage.uniform_filter1d(d,3,axis=0,mode='nearest'),1e-11)
 occ=np.mean(smoothstep(r[42:92],1.8,3.5),axis=0); wide=smoothstep(occ,.15,.40)
 persist=np.minimum(wide,np.r_[0,wide[:-1]]);persist=np.minimum(persist,np.r_[0,0,wide[:-2]])
 q=np.zeros(len(v))
 for i in range(0,len(v),16):q[i:i+16]=np.quantile(v[max(0,i-999):i+1],.9)
 return .15*band[:,None]*smoothstep(r,1.5,4)*persist[None,:]*smoothstep(q,5,8)[None,:]
def main():
 i=int(sys.argv[1]);c=cases('test')[i];model=faster_whisper.WhisperModel('/tmp/nr_asr',device='cpu',compute_type='int8',cpu_threads=2,local_files_only=True)
 cache={}
 for f in list((P.parent/'fricative').glob('*.jsonl'))+list((P/'first_pass').glob('*.jsonl')):
  for l in f.read_text().splitlines():
   r=json.loads(l)
   if r['method']=='base':cache[r['audio_sha256']]=r['hyp']
 out=P/f'fixed_{i}.jsonl';done={(r['snr'],r['method']) for r in map(json.loads,out.read_text().splitlines())} if out.exists() else set()
 for snr in SNRS:
  if all((snr,m) in done for m in ("base","selective")):continue
  s,n=mixture(c,snr);o=c['offset'];zs,zn,p,d=features(s,n);v=evidence(p,d);g,_=adaptive(v);G=spectral(p,d,OLD[LEVEL[snr]]);a=protect(p,d,v)
  for method,M in [('base',G),('selective',G+(a.astype(G.dtype)*(1-G)))]:
   if (snr,method) in done:
    if method=='base':base_hash=next(r['audio_sha256'] for r in map(json.loads,out.read_text().splitlines()) if r['snr']==snr and r['method']=='base')
    continue
   mask=M*g[None,:];ps,pn=inverse(zs,mask,len(s)),inverse(zn,mask,len(n));audio=np.ascontiguousarray((ps+pn)[o:],dtype=np.float32);h=digest(audio.tobytes());hit=h in cache
   if hit:hyp=cache[h]
   else:
    segs,_=model.transcribe(sig.resample_poly(audio,2,1),language='en',beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False);hyp=' '.join(x.text for x in segs)
    cache[h]=hyp
   if method=='selective' and not np.any(a):assert h==base_hash
   if method=='base':base_hash=h
   row=dict(cache_hit=hit,protected_frame_fraction=float(np.mean(np.max(a[:,o//64:],axis=0)>.001)),mean_protect=float(np.mean(a[:,o//64:])),speaker=c['speaker'],case=c['id'],source_sha256=c['source_sha256'],seed=c['seed'],snr=snr,method=method,ref=c['ref'],hyp=hyp,**counts(c['ref'],hyp),noise_att=atten(n[o:],pn[o:]),speech_att=atten(s[o:],ps[o:]),audio_sha256=digest(audio.tobytes()));
   with out.open('a') as fo:fo.write(json.dumps(row)+'\n')
   print(c['speaker'],snr,method,row['N']-row['S']-row['D'],row['N'],row['I'],flush=True)
if __name__=='__main__':main()
