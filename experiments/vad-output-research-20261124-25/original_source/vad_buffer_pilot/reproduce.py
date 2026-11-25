import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import numpy as np, scipy.signal as sig, soundfile as sf, tarfile, io, subprocess, json, sys, pathlib, concurrent.futures as cf, zipfile
ROOT=pathlib.Path(__file__).resolve().parent; DATA=ROOT.parent; FS=8000; H=160; W=256
SNRS=[-10,-7.5,-5,-2.5,0]; NAMES=['gaussian','furnace','solar']; SPEAKERS=['61','121','237','260','2830','6930']
MODEL=ROOT/'model'; MODEL.mkdir(exist_ok=True)
with zipfile.ZipFile(DATA/'SSB_Speech_Lab_v4_2_0_Complete_Clean.zip') as z:
 for n in ['vad_model.py','vad_stream.py','models/vad_v7_cnn_gru.pt']:
  p=MODEL/n;p.parent.mkdir(exist_ok=True);p.write_bytes(z.read('SSB_Speech_Lab_v4_2_0/'+n))
sys.path.insert(0,str(MODEL))
def bp(x):return sig.sosfilt(sig.butter(4,[250,2950],btype='bandpass',fs=FS,output='sos'),x).astype('float32')
def rms(x):return np.sqrt(np.mean(x*x))
def prepare():
 clips={s:[] for s in SPEAKERS}
 with tarfile.open(DATA/'test-clean.tar.gz','r|gz') as t:
  for m in t:
   if not m.name.endswith('.flac'):continue
   s=m.name.split('/')[-1].split('-')[0]
   if s not in clips or len(clips[s])>=2:continue
   x,fs=sf.read(io.BytesIO(t.extractfile(m).read()),dtype='float32')
   if 3<=len(x)/fs<=6.5:
    x=bp(sig.resample_poly(x,1,2)); x=x/(rms(x)+1e-9)*.05; clips[s].append((m.name,x))
   if all(len(v)==2 for v in clips.values()):break
 assert all(len(v)==2 for v in clips.values()),[(k,len(v)) for k,v in clips.items()]
 for s,v in clips.items():
  x=np.concatenate([np.zeros(3*FS),v[0][1],np.zeros(2*FS),v[1][1],np.zeros(3*FS)]).astype('float32'); np.save(ROOT/f'clean_{s}.npy',x)
  starts=[3*FS,5*FS+len(v[0][1])]; ends=[starts[i]+len(v[i][1]) for i in range(2)]
  (ROOT/f'clean_{s}.json').write_text(json.dumps({'files':[a[0] for a in v],'starts':starts,'ends':ends}))
 for name,file in [('furnace','Furnace Noise 1.mp4'),('solar','Solar noise 1a.mp4')]:
  raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(DATA/file),'-f','f32le','-ac','1','-ar',str(FS),'-']); np.save(ROOT/f'noise_{name}.npy',bp(np.frombuffer(raw,dtype='<f4')))
def init():
 global torch,net,enh
 import torch
 torch.set_num_threads(1);torch.set_num_interop_threads(1)
 from vad_model import CausalCNNGRU
 from dpdfnet import StreamEnhancer
 net=CausalCNNGRU();obj=torch.load(MODEL/'models/vad_v7_cnn_gru.pt',map_location='cpu',weights_only=False);net.load_state_dict(obj.get('state_dict',obj.get('model',obj.get('model_state_dict',obj))) if isinstance(obj,dict) else obj);net.eval()
 enh=StreamEnhancer(model='dpdfnet2_8khz',onnx_path=DATA/'dpdfnet2_8khz(1).onnx')
def prob(x):
 frames=np.lib.stride_tricks.sliding_window_view(x,W)[::H]; feat=np.log1p(35*np.abs(np.fft.rfft(frames*np.hanning(W),axis=1))/W).astype('float32'); out=[]
 with torch.inference_mode():
  first=min(127,len(feat)); out.extend(torch.sigmoid(net(torch.from_numpy(feat[:first].T[None].copy())))[0].numpy())
  if len(feat)>127:
   windows=np.lib.stride_tricks.sliding_window_view(feat,128,axis=0)
   for i in range(0,len(windows),64):out.extend(torch.sigmoid(net(torch.from_numpy(windows[i:i+64].copy()))[:,-1]).numpy())
 return np.array(out)
def run(task):
 s,n,snr=task; path=ROOT/f'{s}_{n}_{snr}.npz'
 if path.exists():return str(path)
 x=np.load(ROOT/f'clean_{s}.npy');meta=json.loads((ROOT/f'clean_{s}.json').read_text()); rng=np.random.default_rng(int(s)*10+NAMES.index(n));
 if n=='gaussian':noise=bp(rng.normal(size=len(x)))
 else:
  a=np.load(ROOT/f'noise_{n}.npy'); a=np.concatenate([a,a[::-1],a]); offset=rng.integers(0,max(1,len(a)-len(x)));noise=a[offset:offset+len(x)].copy()
 mask=np.zeros(len(x),bool)
 for a,b in zip(meta['starts'],meta['ends']):mask[a:b]=True
 noise*=rms(x[mask])/rms(noise[mask])*10**(-snr/20); mix=x+noise
 enh.reset(); y=enh.process(np.pad(mix,(0,FS//10)),FS); y=np.pad(y,(0,max(0,len(x)+320-len(y))))
 y=np.pad(y,(80,0))[:len(x)]; p=prob(mix); q=prob(y); t=np.arange(len(p))*H+W
 fr=np.lib.stride_tricks.sliding_window_view(x,W)[::H]; level=np.sqrt(np.mean(fr**2,axis=1)); label=level>=max(.001, np.max(level)*10**(-35/20)); interval=mask[np.minimum(t-1,len(mask)-1)]
 outpow=np.array([np.mean(y[max(0,i-H):i]**2) for i in t]); rawpow=np.array([np.mean(mix[max(0,i-H):i]**2) for i in t]);
 c=sig.correlate(y,x,method='fft'); mid=len(x)-1; lag=int(np.argmax(np.abs(c[mid-800:mid+801]))-800)
 np.savez_compressed(path,p=p,q=q,label=label,interval=interval,t=t/FS,outpow=outpow,rawpow=rawpow,lag=lag,starts=np.array(meta['starts'])/FS,ends=np.array(meta['ends'])/FS)
 return f'{s} {n} {snr}: lag {lag/FS*1000:.1f} ms'
if __name__=='__main__':
 if not all((ROOT/f'clean_{s}.npy').exists() for s in SPEAKERS):prepare()
 tasks=[(s,n,v) for n in NAMES for v in SNRS for s in SPEAKERS]
 with cf.ProcessPoolExecutor(max_workers=4,initializer=init) as ex:
  for result in ex.map(run,tasks): print(result,flush=True)
