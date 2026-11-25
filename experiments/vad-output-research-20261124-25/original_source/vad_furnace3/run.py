import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import sys,pathlib,json,subprocess,tempfile,concurrent.futures as cf
import numpy as np,pandas as pd,scipy.signal as sig
ROOT=pathlib.Path(__file__).resolve().parent; BASE=ROOT.parent/'vad_buffer_pilot';sys.path.insert(0,str(BASE));import reproduce as r
from sweep import control
FS=8000; files={'furnace3':'LiveAudio_2026-11-15_15-01-25_AF(1).wav'}
for n,f in files.items():
 raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(ROOT.parent/f),'-f','f32le','-ac','1','-ar','8000','-']);np.save(ROOT/f'{n}.npy',r.bp(np.frombuffer(raw,dtype='<f4')))
FRAME=ROOT/'frames';FRAME.mkdir(exist_ok=True)
def notch(x,n,strength=.7):
 kind='solar' if n.startswith('solar') else 'furnace'; hop=4800 if kind=='solar' else 384; nfft=32768 if kind=='solar' else 4096; bins=min(nfft//2,int(4000*nfft/48000)+50)
 x48=sig.resample_poly(x,6,1).astype('float32'); xx=np.pad(x48,(nfft,0)); win=np.blackman(nfft); prev=np.zeros(bins); spectra=[]
 for pos in range(hop,len(x48),hop):
  v=np.abs(np.fft.rfft(xx[pos:pos+nfft]*win))[:bins]/nfft;prev=.2*prev+.8*v;spectra.append(20*np.log10(np.maximum(prev,1e-10)))
 with tempfile.TemporaryDirectory() as td:
  p=pathlib.Path(td);x48.tofile(p/'x');np.asarray(spectra,dtype='float32').tofile(p/'spec');subprocess.run(['node',str(ROOT/'replay.js'),str(p/'x'),str(p/'spec'),str(p/'y'),str(p/'diag'),kind,str(hop),str(nfft),str(bins),str(strength)],check=True);y=np.fromfile(p/'y',dtype='float32');events=json.loads((p/'diag').read_text())
 return sig.resample_poly(y,1,6)[:len(x)],events

def work(task):
 s,n,snr=task;out=FRAME/f'{s}_{n}_{snr}.npz';
 if out.exists():return str(out)
 clean=np.load(BASE/f'clean_{s}.npy');meta=json.loads((BASE/f'clean_{s}.json').read_text());x=np.pad(clean,(7*FS,0));starts=np.array(meta['starts'])+7*FS;ends=np.array(meta['ends'])+7*FS;mask=np.zeros(len(x),bool)
 for a,b in zip(starts,ends):mask[a:b]=True
 a=np.load(ROOT/f'{n}.npy'); a=np.tile(np.r_[a,a[::-1]],3);rng=np.random.default_rng(int(s)+113);off=rng.integers(0,len(a)-len(x));noise=a[off:off+len(x)].copy();noise*=r.rms(x[mask])/r.rms(noise[mask])*10**(-snr/20);mix=x+noise
 y,events=notch(mix,n);t=(np.arange((len(x)-r.W)//r.H+1)*r.H+r.W)/FS;fr=np.lib.stride_tricks.sliding_window_view(x,r.W)[::r.H];lev=np.sqrt(np.mean(fr**2,axis=1));label=lev>=max(.001,np.max(lev)*10**(-35/20));data={'t':t,'starts':starts/FS,'ends':ends/FS,'label':label}
 def feat(w,name,lag):
  z=r.prob(w);tt=np.rint(t*FS).astype(int);pow=np.array([np.mean(w[max(0,i-r.H):i]**2) for i in tt]);la=np.interp(t-lag/FS,t,label.astype(float),left=0,right=0)>=.5;qu=t>=8;on=np.zeros(len(t),bool)
  for a,b in zip(starts/FS,ends/FS):
   qu &= ~((t>=a+lag/FS-.1)&(t<b+lag/FS+.5));first=t[(t>=a+lag/FS)&(t<b+lag/FS)&la]
   if len(first):on|=(t>=first[0])&(t<first[0]+.2)
  data.update({name+'_p':z,name+'_power':pow,name+'_lab':la,name+'_quiet':qu&~la,name+'_onset':on&la})
 def df(w):
  r.enh.reset();v=r.enh.process(np.pad(w,(0,800)),FS);return np.pad(v,(80,max(0,len(w)-len(v)-80)))[:len(w)]
 feat(mix,'raw',0);feat(y,'comb',0);feat(df(mix),'dpdf',400);feat(df(y),'comb_dpdf',400)
 data['mean_lines']=np.mean([a['lines'] for a in events if a['t']>=8]);data['lock_fraction']=np.mean([a['mode'] in ('locked','hold') for a in events if a['t']>=8]);data['notch_noise_db']=10*np.log10(data['raw_power'][data['raw_quiet']].sum()/data['comb_power'][data['comb_quiet']].sum());np.savez_compressed(out,**data);return f'{s} {n} {snr} lines {data["mean_lines"]:.1f} lock {data["lock_fraction"]:.2f} noise reduction {data["notch_noise_db"]:.1f}'
if __name__=='__main__':
 tasks=[(s,n,v) for n in files for v in [-10,-5,0] for s in r.SPEAKERS]
 with cf.ProcessPoolExecutor(max_workers=4,initializer=r.init) as ex:
  for z in ex.map(work,tasks):print(z,flush=True)
