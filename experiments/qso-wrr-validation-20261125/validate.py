from pathlib import Path
import sys,os,json,tarfile
for k in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS']:os.environ[k]='1'
import numpy as np,pandas as pd,soundfile as sf,scipy.signal as sg
from scipy.ndimage import maximum_filter1d,uniform_filter1d
O=Path(__file__).parent; R=O.parent/'rfi_vad_screen'; G=O.parent/'qso_gap_experiment'
sys.path[:0]=[str(R),str(G),str(O.parent/'long_noise_floor'),str(O.parent/'output_qso_pilot')]
import sweep as sw, neural
from pilot import kp
from replay import speechgain,gate
from long_protect import track,longgain
from asr_pilot import score
import audit_asr as a
FS=8000
import io
EXCLUDE={'61','121','237','260','2830','6930','1320','5639','7729','2277','2035','2086'}
def select():
 sources={};refs={}
 with tarfile.open(O.parent/'test-clean.tar.gz','r|gz') as tar:
  for m in tar:
   if m.name.endswith('.trans.txt'):
    for line in tar.extractfile(m).read().decode().splitlines():
     k,txt=line.split(' ',1);refs[k]=txt
   if m.name.endswith('.flac') and len(sources)<6:
    key=Path(m.name).stem;sp=key.split('-')[0]
    if sp in EXCLUDE or sp in sources:continue
    x,fs=sf.read(io.BytesIO(tar.extractfile(m).read()),dtype='float32')
    if 5<=len(x)/fs<=9:
     np.save(O/f'{sp}.npy',sw.bp(sg.resample_poly(x,FS,fs)));sources[sp]=m.name
   if len(sources)==6 and all(Path(v).stem in refs for v in sources.values()):break
 assert len(sources)==6
 data=[dict(speaker=k,file=v,reference=refs[Path(v).stem]) for k,v in sorted(sources.items())];(O/'sources.json').write_text(json.dumps(data,indent=2));return data
def init():neural.setup();a.init()

def eval_case(task):
 cid,noise,contrast,snr,meta=task; sw.P=[(70,70)]; clips=[np.load(O/f"{m['speaker']}.npy") for m in meta];parts=[np.zeros(4*FS)]; bounds=[];at=4*FS
 for j,(x,amp) in enumerate(zip(clips,[.05,.05*10**(-contrast/20),.05])):
  x=x/sw.rms(x)*amp;parts.append(x);bounds.append((at,at+len(x)));at+=len(x);gap=[2.,.7,6.][j];parts.append(np.zeros(round(gap*FS)));at+=round(gap*FS)
 clean=np.concatenate(parts).astype('float32')
 if noise=='furnace':
  n,s=sf.read(str(O.parent/'Furnace recording AF.wav'),dtype='float32');n=sw.bp(sg.resample_poly(n,FS,s))
 else:n=np.load(R/'noise'/f'{int(noise):02}.npy')
 n=np.tile(np.r_[n,n[::-1]],int(np.ceil(len(clean)/len(n)))+1)[:len(clean)].copy();n*=.05/sw.rms(n)*10**(-snr/20);x=(clean+n)*10**(3/20);cf=sw.paths(x)[0]
 neural.df.reset();z=neural.df.process(np.pad(x,(0,800)),FS)[320:320+len(x)];z=np.pad(z,(0,max(0,len(x)-len(z))));pr=sw.prob(np.stack([cf,z]));p=np.stack([kp(cf),kp(z),kp(x),kp(clean)]);L=min(p.shape[1],pr.shape[1]);p=p[:,:L];pr=pr[:,:L];t=(np.arange(L)*160+256)/FS;g=speechgain(p[0],pr[0]);raw=uniform_filter1d(p[2],5,origin=2,mode='nearest');cp=uniform_filter1d(p[0],5,origin=2,mode='nearest');ratio=maximum_filter1d(10*np.log10(np.maximum(p[1],1e-20)/np.maximum(p[2],1e-20)),3,origin=1,mode='nearest');rf,cfloor,valid=track(raw,cp,pr[1],ratio,6.);excess=10*np.log10(np.maximum(raw,1e-20)/np.maximum(rf,1e-20));ad=(pr[1]>=.2)|(ratio>=-65)|((pr[0]>=.2)&((excess>=1)|~valid));base=np.minimum(gate(g,ad,35,5,15,20,0),np.maximum(gate(g,ad,15,5,15,20,3),10**(-2.5/20)));persist=uniform_filter1d((ratio>=-65).astype(float),10,origin=4,mode='nearest')>=.8-1e-8;guard=(pr[1]>=.2)|persist|((pr[0]>=.35)&((excess>=6)|~valid));quiet=(pr[1]<.1)&~persist&(excess<6);pg=np.minimum(base,longgain(g,np.ones_like(base),cfloor,guard,quiet,valid,1.5,-55.,35.,45,.25));sample_t=np.arange(len(cf))/FS
 results=[]
 for name,m in [('raw',np.ones_like(g)),('speech_gain_only',g),('complete_controller',g*pg)]:
  y=(x if name=='raw' else cf)*np.interp(sample_t,t,m,left=1,right=m[-1]);y=np.clip(y,-.985,.985)
  for j,(lo,hi) in enumerate(bounds):
   z=y[max(0,lo-2400):hi+2400].astype('float32');ref=meta[j]['reference'];hyp=a.decode(z);nw,err,cor=score(ref,hyp);results.append(dict(case=cid,noise=noise,contrast=contrast,strong_nominal_snr=snr,speaker=meta[j]['speaker'],operator=j,controller=name,words=nw,errors=err,correct=cor,reference=ref,hypothesis=hyp))
 pd.DataFrame(results).to_csv(O/f'case_{cid}.csv',index=False);return results
if __name__=='__main__':
 import concurrent.futures as f
 rows=[];meta=select();print(meta,flush=True);tasks=[(0,'furnace',10,5,meta[:3]),(1,'16',15,5,meta[3:]),(2,'14',10,0,meta[3:]),(3,'2',15,0,meta[:3])]
 with f.ProcessPoolExecutor(max_workers=4,initializer=init) as ex:
  for r in ex.map(eval_case,tasks):
   rows+=r;pd.DataFrame(rows).to_csv(O/'asr_observations.csv',index=False);print('complete',len(rows),flush=True)
   df=pd.DataFrame(rows);s=df.groupby('controller')[['words','errors','correct']].sum();s['wer']=100*s.errors/s.words;s['wrr']=100*s.correct/s.words;s.to_csv(O/'asr_summary.csv');print(s,flush=True)
