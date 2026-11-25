from pathlib import Path
import sys,os,tarfile,io
for k in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS']:os.environ[k]='1'
O=Path(__file__).parent; R=O.parent/'rfi_vad_screen';sys.path.insert(0,str(R));import sweep as sw,neural
sys.path.insert(0,str(O.parent/'output_qso_pilot'));from pilot import kp
import numpy as np,scipy.signal as sg,soundfile as sf
FS=8000

def prep(a):
 i,c=a;dest=O/'holdout'/f'frames_{i}_{c}.npz';
 if dest.exists():return str(dest)
 clips=[np.load(f) for f in sorted((O/'speech').glob('*.npy'))];parts=[np.zeros(4*FS)];bounds=[];at=4*FS
 for j,(x,amp) in enumerate(zip(clips,[.05,.05*10**(-c/20),.05])):
  x=x/sw.rms(x)*amp;parts.append(x);bounds.append((at,at+len(x)));at+=len(x);gap=[2.,.7,6.][j];parts.append(np.zeros(round(gap*FS)));at+=round(gap*FS)
 clean=np.concatenate(parts).astype('float32');a=np.load(R/'noise'/f'{i:02}.npy');a=np.tile(np.r_[a,a[::-1]],int(np.ceil(len(clean)/len(a)))+1)[:len(clean)].copy();a*=.05/sw.rms(a)*10**(-5/20);x=(clean+a)*10**(3/20);sw.P=[(70,70)];cf=sw.paths(x)[0];neural.df.reset();z=neural.df.process(np.pad(x,(0,800)),FS);z=z[320:320+len(x)];z=np.pad(z,(0,max(0,len(x)-len(z))));probs=sw.prob(np.stack([cf,z]));p=np.stack([kp(cf),kp(z),kp(x),kp(clean)]);L=min(p.shape[1],probs.shape[1]);p=p[:,:L];probs=probs[:,:L];t=(np.arange(L)*160+256)/FS;turn=[];ons=[]
 for a,b in bounds:
  m=(t>=a/FS)&(t<b/FS);l=m&(p[3]>max(p[3,m].max()*10**(-35/10),1e-10));turn.append(l);ons.append(l&(t<t[l][0]+.2))
 np.savez_compressed(dest,p=p,prob=probs,t=t,turn=turn,on=ons,bounds=bounds);return str(dest)
if __name__=='__main__':
 import concurrent.futures as cf,json
 (O/'holdout').mkdir(exist_ok=True);(O/'speech').mkdir(exist_ok=True)
 sources={}
 with tarfile.open(O.parent/'dev-clean.tar.gz','r|gz') as tar:
  for m in tar:
   if not m.name.endswith('.flac'):continue
   s=Path(m.name).name.split('-')[0]
   if s in sources:continue
   x,fs=sf.read(io.BytesIO(tar.extractfile(m).read()),dtype='float32')
   if not 4<=len(x)/fs<=9:continue
   x=sw.bp(sg.resample_poly(x,FS,fs));np.save(O/'speech'/f'{s}.npy',x);sources[s]=m.name
   if len(sources)==3:break
 (O/'holdout_speech.json').write_text(json.dumps(sources,indent=2));print(sources,flush=True)
 with cf.ProcessPoolExecutor(max_workers=3,initializer=neural.setup) as ex:
  for f in ex.map(prep,[(i,c) for i in [1,3,12,20,28,9] for c in [10,15]]): print(f,flush=True)
