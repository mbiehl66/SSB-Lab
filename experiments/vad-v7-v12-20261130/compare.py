import io,zipfile,json,subprocess,sys
from pathlib import Path
import numpy as np,soundfile as sf
from scipy import signal
import onnxruntime as ort
P=Path('/mnt/data');O=P/'vad_comparison';M=P/'vad_onnx_migration';SR=8000;HOP=160;WIN=256;SNRS=[-20,-15,-10,-5,0,5,10]
opts=ort.SessionOptions();opts.intra_op_num_threads=1;opts.inter_op_num_threads=1
sessions={m:ort.InferenceSession(str(M/f),sess_options=opts,providers=['CPUExecutionProvider']) for m,f in [('v7','vad_v7_cnn_gru.onnx'),('v12','vad_v12_norm.onnx')]}
win=np.hanning(WIN).astype(np.float32);hannpow=np.mean(win**2);alpha=1-np.exp(-.02/.4)
sos=signal.butter(4,[300,2800],fs=SR,btype='bandpass',output='sos')
def band(x):return signal.sosfilt(sos,x).astype(np.float32)
def decode(path):return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(path),'-vn','-ar','8000','-ac','1','-f','f32le','-']),dtype='<f4')
def rms(x):return np.sqrt(np.mean(x*x)+1e-14)
def features(x):
 frames=np.lib.stride_tricks.sliding_window_view(x,WIN)[::HOP];mag=np.abs(np.fft.rfft(frames*win,axis=1))/WIN
 power=(2*np.sum(mag**2,axis=1)-mag[:,0]**2-mag[:,-1]**2)/hannpow
 sm=signal.lfilter([alpha],[1,-(1-alpha)],power,zi=[(1-alpha)*power[0]])[0]
 gain=np.clip(10**(-26/20)/np.sqrt(np.maximum(sm,1e-12)),10**(-12/20),10**(12/20))
 return {'v7':np.log1p(35*mag).astype(np.float32),'v12':np.log1p(35*mag*gain[:,None]).astype(np.float32)}
def predict(m,f):
 s=sessions[m];n=len(f);out=np.empty(n,np.float32)
 for i in range(min(n,127)):out[i]=s.run(None,{'features':f[:i+1].T[None].copy()})[0][0]
 if n>=128:
  windows=np.lib.stride_tricks.sliding_window_view(f,128,axis=0)
  for i in range(0,len(windows),32):out[127+i:127+min(i+32,len(windows))]=s.run(None,{'features':np.ascontiguousarray(windows[i:i+32])})[0]
 return out
split=sys.argv[1];idx=int(sys.argv[2]);rng=np.random.default_rng(72061+idx+(split=='test')*100)
noise={typ:band(decode(P/files[split=='test'])) for typ,files in [('solar',['Solar noise 1a.mp4','Solar noise 2a.mp4']),('furnace',['Furnace Noise 1.mp4','Furnace noise 2a.mp4'])]}
with zipfile.ZipFile(P/'SSB_LibriSpeech_FLAC_part_04.zip') as z:
 names=[];seen=set()
 for n in z.namelist():
  if '/'+split+'/' not in n or not n.endswith('.flac'):continue
  speaker=Path(n).stem.split('_')[1]
  if speaker in seen:continue
  seen.add(speaker);names.append(n)
 name=names[idx];speaker=Path(name).stem.split('_')[1];x,sr=sf.read(io.BytesIO(z.read(name)),dtype='float32');x=x if x.ndim==1 else x.mean(1)
from math import gcd
g=gcd(sr,SR);x=band(signal.resample_poly(x,SR//g,sr//g));segs=[x[i:i+3*SR] for i in range(12*SR,min(len(x)-3*SR,42*SR),3*SR)];x=max(segs,key=rms);x=x/rms(x)*10**(-26/20)
speech=np.zeros(SR*8,np.float32);speech[2*SR:5*SR]=x
t=(np.arange(0,len(speech)-WIN+1,HOP)+WIN)/SR;cle=np.lib.stride_tricks.sliding_window_view(speech,WIN)[::HOP]
y=np.full(len(t),-1,np.int8);y[(t<=2)|(t>=5+WIN/SR)]=0;y[(t>2+WIN/SR)&(t<=5)&(np.sqrt(np.mean(cle*cle,axis=1))>rms(x)*10**(-30/20))]=1
rows=[];arr=[]
for typ in ['broadband','solar','furnace']:
 if typ=='broadband':n=band(rng.standard_normal(len(speech)))
 else:
  q=noise[typ];off=int(rng.integers(len(q)));n=np.take(q,np.arange(len(speech))+off,mode='wrap')
 for snr in SNRS:
  ns=n/rms(n[2*SR:5*SR])*rms(x)*10**(-snr/20);mix=speech+ns;gain=min(1.,.98/max(np.max(np.abs(mix)),1e-8));mix*=gain
  hi=signal.resample_poly(mix,6,1).astype(np.float32);lo=np.concatenate([signal.resample_poly(hi[i:i+4800],1,6) for i in range(0,len(hi),4800)]).astype(np.float32)
  f=features(lo);p7=predict('v7',f['v7']);p12=predict('v12',f['v12']);arr.append(np.stack([t,y,p7,p12],axis=1));rows.append(dict(split=split,speaker=speaker,source=name,noise=typ,snr=snr,common_gain=float(gain)))
 stem=O/f'{split}{idx}';np.savez_compressed(str(stem)+'.npz',values=np.stack(arr));Path(str(stem)+'.json').write_text(json.dumps(rows,indent=2));print(split,speaker,typ,len(rows),flush=True)
