from pathlib import Path
import sys,os,json,tarfile
for k in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS']:os.environ[k]='1'
import numpy as np,pandas as pd,soundfile as sf,scipy.signal as sg
from scipy.ndimage import maximum_filter1d,uniform_filter1d
O=Path(__file__).parent; R=O.parent/'rfi_vad_screen'; G=O.parent/'qso_gap_experiment'
sys.path[:0]=[str(R),str(G),str(O.parent/'long_noise_floor')]
import sweep as sw
from replay import speechgain,gate
from long_protect import track,longgain
from asr_pilot import score
import audit_asr as a
FS=8000
sources=json.loads((R/'speech_sources.json').read_text())
refs={};wanted={Path(v).stem for v in sources.values()}
with tarfile.open(O.parent/'test-clean.tar.gz','r|gz') as tar:
 for m in tar:
  if not m.name.endswith('.trans.txt'):continue
  for line in tar.extractfile(m).read().decode().splitlines():
   k,txt=line.split(' ',1)
   if k in wanted:refs[k]=txt
  if len(refs)==len(wanted):break

def eval_case(task):
 noise,contrast=task; sw.P=[(70,70)]; clips=[np.load(f) for f in sorted((R/'speech').glob('*.npy'))];parts=[np.zeros(4*FS)]; bounds=[];at=4*FS
 for j,(x,amp) in enumerate(zip(clips,[.05,.05*10**(-contrast/20),.05])):
  x=x/sw.rms(x)*amp;parts.append(x);bounds.append((at,at+len(x)));at+=len(x);gap=[2.,.7,6.][j];parts.append(np.zeros(round(gap*FS)));at+=round(gap*FS)
 clean=np.concatenate(parts).astype('float32')
 if noise=='furnace':
  n,s=sf.read(str(O.parent/'LiveAudio_2026-11-15_15-01-25_AF(1).wav'),dtype='float32');n=sw.bp(sg.resample_poly(n,FS,s))
 else:n=np.load(R/'noise'/f'{int(noise):02}.npy')
 n=np.tile(np.r_[n,n[::-1]],int(np.ceil(len(clean)/len(n)))+1)[:len(clean)].copy();n*=.05/sw.rms(n)*10**(-5/20);x=(clean+n)*10**(3/20);cf=sw.paths(x)[0]
 d=np.load(G/'development_frames'/f'frames_{noise}_{contrast}.npz');p,pr,t=[d[k] for k in ['p','prob','t']];g=speechgain(p[0],pr[0]);raw=uniform_filter1d(p[2],5,origin=2,mode='nearest');cp=uniform_filter1d(p[0],5,origin=2,mode='nearest');ratio=maximum_filter1d(10*np.log10(np.maximum(p[1],1e-20)/np.maximum(p[2],1e-20)),3,origin=1,mode='nearest');rf,cfloor,valid=track(raw,cp,pr[1],ratio,6.);excess=10*np.log10(np.maximum(raw,1e-20)/np.maximum(rf,1e-20));ad=(pr[1]>=.2)|(ratio>=-65)|((pr[0]>=.2)&((excess>=1)|~valid));base=np.minimum(gate(g,ad,35,5,15,20,0),np.maximum(gate(g,ad,15,5,15,20,3),10**(-2.5/20)));persist=uniform_filter1d((ratio>=-65).astype(float),10,origin=4,mode='nearest')>=.8-1e-8;guard=(pr[1]>=.2)|persist|((pr[0]>=.35)&((excess>=6)|~valid));quiet=(pr[1]<.1)&~persist&(excess<6);pg=np.minimum(base,longgain(g,np.ones_like(base),cfloor,guard,quiet,valid,1.5,-55.,35.,45,.25));sample_t=np.arange(len(cf))/FS
 # verify reconstructed waveform matches cached audible power
 from scipy.signal import resample_poly,lfilter
 y=resample_poly(cf,6,1);y=lfilter([1.53512485958697,-2.69169618940638,1.19839281085285],[1,-1.69065929318241,.73248077421585],y);y=lfilter([1,-2,1],[1,-1.99004745483398,.99007225036621],y);cp2=np.mean(y[:len(y)//960*960].reshape(-1,960)**2,axis=1)[:len(t)]
 assert np.allclose(cp2,p[0],rtol=1e-4,atol=1e-10), 'reconstructed CF differs from cache'
 results=[]
 for name,m in [('speech_gain_only',g),('complete_controller',g*pg)]:
  y=cf*np.interp(sample_t,t,m,left=1,right=m[-1]);y=np.clip(y,-.985,.985)
  for j,(lo,hi) in enumerate(bounds):
   z=y[max(0,lo-2400):hi+2400].astype('float32');ref=refs[Path(sources[sorted(sources)[j]]).stem];hyp=a.decode(z);nw,err,cor=score(ref,hyp);results.append(dict(noise=noise,contrast=contrast,operator=j,controller=name,words=nw,errors=err,correct=cor,reference=ref,hypothesis=hyp))
 return results
if __name__=='__main__':
 import concurrent.futures as f
 rows=[]
 with f.ProcessPoolExecutor(max_workers=2,initializer=a.init) as ex:
  for r in ex.map(eval_case,[('furnace',10),('4',15)]):
   rows+=r;pd.DataFrame(rows).to_csv(O/'asr_observations.csv',index=False);print('complete',len(rows),flush=True)
   df=pd.DataFrame(rows);s=df.groupby('controller')[['words','errors','correct']].sum();s['wer']=100*s.errors/s.words;s['wrr']=100*s.correct/s.words;s.to_csv(O/'asr_summary.csv');print(s,flush=True)
