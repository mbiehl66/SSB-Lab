from sweep import *
import sweep
sys.path.insert(0,str(R/'deps'))
from dpdfnet import StreamEnhancer

def setup():
 global df
 sweep.init();df=StreamEnhancer(model='dpdfnet2_8khz',onnx_path=R.parent/'dpdfnet2_8khz(1).onnx')
def mix_for(i,s,v):
 x=np.load(R/'speech'/f'{s}.npy');n=np.load(R/'noise'/f'{i:02}.npy');clean=np.r_[np.zeros(6*FS),x,np.zeros(3*FS)].astype('float32');L=len(clean);data=np.load(R/'frames'/f'{i:02}_{s}_{v}.npz');a=n if len(n)>=L else np.tile(np.r_[n,n[::-1]],int(np.ceil(L/max(1,len(n))))+1);start=int(round(float(data['offset'])*FS));noise=a[start:start+L].copy();noise*=rms(x)/max(rms(noise[6*FS:6*FS+len(x)]),1e-10)*10**(-v/20);return clean,clean+noise

def task(a):
 i,s,v=a;path=R/'df_frames'/f'{i:02}_{s}_{v}.npz'
 if path.exists():return
 clean,mix=mix_for(i,s,v);df.reset();y=df.process(np.pad(mix,(0,800)),FS);L=len(mix);# 40 ms native waveform lag from previous verified experiments
 y=y[320:320+L];y=np.pad(y,(0,max(0,L-len(y))));c=sg.correlate(y,clean,method='fft');mid=L-1;lag=int(np.argmax(np.abs(c[mid-800:mid+801]))-800);p=sweep.prob(y[None])[0];d=np.load(R/'frames'/f'{i:02}_{s}_{v}.npz');power=np.mean(np.lib.stride_tricks.sliding_window_view(y,H)[W-H::H]**2,axis=-1)[:len(p)];np.savez_compressed(path,p=p,lab=d['lab'],quiet=d['quiet'],onset=d['onset'],power=power,t=d['t'],residual_lag=lag)
if __name__=='__main__':
 import concurrent.futures as cf
 (R/'df_frames').mkdir(exist_ok=True);lo,hi=map(int,sys.argv[1:]);speakers=[f.stem for f in (R/'speech').glob('*.npy')];tasks=[(i,s,v) for i in range(lo,hi) for s in speakers for v in [-10,-5,0]]
 with cf.ProcessPoolExecutor(max_workers=4,initializer=setup) as ex:
  for k,_ in enumerate(ex.map(task,tasks),1):
   if k%9==0:print('DPDF',k,'/',len(tasks),flush=True)
