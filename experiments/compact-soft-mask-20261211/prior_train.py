import os,glob,zipfile,io,csv,time
import numpy as np, scipy.signal as sig, soundfile as sf, torch
from torch import nn
import torch.nn.functional as F
from pathlib import Path
ROOT=Path(__file__).resolve().parent
FS=8000; N=160; H=80; LO=6; HI=63; BINS=HI-LO; WIDTH=48; TAPS=3
SOS=sig.butter(6,[300,3100],fs=FS,btype='bandpass',output='sos')
def bp(x):return sig.sosfilt(SOS,x,axis=-1).astype(np.float32)
def load(split):
 data=[]
 for p in sorted(glob.glob('/mnt/data/SSB_LibriSpeech_FLAC_part_*.zip')):
  with zipfile.ZipFile(p) as z:
   for n in z.namelist():
    if '/'+split+'/' not in n or not n.endswith('.flac'):continue
    a,sr=sf.read(io.BytesIO(z.read(n)),dtype='float32');a=bp(sig.resample_poly(a,1,2));data.append((Path(n).stem,a))
 return data
class Micro(nn.Module):
 def __init__(self):
  super().__init__();self.rnn1=nn.GRU(BINS+1,WIDTH,batch_first=True);self.rnn2=nn.GRU(WIDTH,WIDTH,batch_first=True);self.out=nn.Linear(WIDTH,BINS*(2*TAPS));nn.init.zeros_(self.out.weight);nn.init.zeros_(self.out.bias)
 def forward(self,x):
  z=x[:,:,LO:HI]; log=(z.abs()+1e-4).log(); mean=log.mean(-1,keepdim=True); feat=torch.cat([(log-mean).clamp(-8,8),mean.clamp(-10,4)],-1);h,_=self.rnn1(feat);h,_=self.rnn2(h);q=self.out(h).reshape(*h.shape[:2],BINS,TAPS,2)
  g0=torch.complex(q[...,0,0].sigmoid(),.45*q[...,0,1].tanh()); y=g0*z
  for k in range(1,TAPS):
   g=torch.complex(.45*q[...,k,0].tanh(),.45*q[...,k,1].tanh()); prev=F.pad(z,(0,0,k,0))[:,:z.shape[1]];y=y+g*prev
  return F.pad(y,(LO,N//2+1-HI))
def stft(x):return torch.stft(x,N,H,window=torch.hann_window(N).sqrt(),center=False,return_complex=True).transpose(1,2)
def inverse(z,length):
 w=torch.hann_window(N).sqrt(); frames=torch.fft.irfft(z,n=N)*w; out=torch.zeros(z.shape[0],length); den=torch.zeros(length)
 for i in range(z.shape[1]):out[:,i*H:i*H+N]+=frames[:,i];den[i*H:i*H+N]+=w*w
 return out/den.clamp_min(1e-5)
def enhance(model,a):
 x=np.pad(a,(H,H+(-len(a))%H)); t=torch.from_numpy(x[None]);
 with torch.no_grad():y=inverse(model(stft(t)),len(x))[0,H:H+len(a)].numpy()
 return y

def batch(data,rng,b=12,secs=1.5):
 L=int(FS*secs); clean=[];noise=[]
 for _ in range(b):
  _,a=data[rng.integers(len(data))];start=rng.integers(len(a)-L);s=a[start:start+L].copy();s=s/(np.sqrt(np.mean(s*s))+1e-5)*10**rng.uniform(-1.7,-.7);n=bp(rng.standard_normal(L));snr=rng.uniform(-12,17);n=n/(np.sqrt(np.mean(n*n))+1e-8)*np.sqrt(np.mean(s*s))*10**(-snr/20);clean.append(s);noise.append(n)
 s=torch.tensor(np.array(clean),dtype=torch.float32);n=torch.tensor(np.array(noise),dtype=torch.float32);return stft(s+n),stft(s)
def loss(y,s):
 ya=y.abs().clamp_min(1e-6);sa=s.abs().clamp_min(1e-6); yc=y*ya.pow(-.7);sc=s*sa.pow(-.7);return ((ya.pow(.3)-sa.pow(.3)).square().mean()+.7*(yc-sc).abs().square().mean())
def main():
 torch.set_num_threads(3);torch.manual_seed(20261211);model=Micro();print('parameters',sum(p.numel() for p in model.parameters()),flush=True)
 train=load('train');dev=load('dev');print('train',len(train),len(set(n.split('_')[1] for n,a in train)),sum(len(a) for n,a in train)/FS/3600,'dev',len(dev),flush=True)
 val=[batch(dev,np.random.default_rng(100+i),b=12) for i in range(4)];opt=torch.optim.AdamW(model.parameters(),lr=.002);best=float('inf');start=time.time();offset=0
 if (ROOT/'latest.pt').exists():
  c=torch.load(ROOT/'latest.pt',weights_only=False);model.load_state_dict(c['state']);opt.load_state_dict(c['opt']);offset=c['step'];best=c['best']
 rng=np.random.default_rng(20261211+offset);log=open(ROOT/'training.csv','a',buffering=1)
 if not offset:log.write('step,train_loss,dev_loss,seconds_in_run\n')
 for step in range(offset+1,offset+int(os.getenv('STEPS','100'))+1):
  x,s=batch(train,rng);opt.zero_grad();v=loss(model(x),s);v.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),3);opt.step()
  if step%25==0 or step==1:
   with torch.no_grad():d=np.mean([loss(model(a),b).item() for a,b in val]);
   print(step,round(v.item(),5),round(d,5),round(time.time()-start,1),flush=True);log.write(f'{step},{v.item()},{d},{time.time()-start}\n'); improved=d<best;best=min(best,d);ck={'state':model.state_dict(),'opt':opt.state_dict(),'step':step,'dev_loss':d,'best':best};torch.save(ck,ROOT/'latest.pt');
   if improved:torch.save({'state':model.state_dict(),'step':step,'dev_loss':d},ROOT/'best.pt')
if __name__=='__main__':main()
