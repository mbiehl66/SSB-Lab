"""Compact baseline-inspired two-stage model, not an exact upstream width-scaled DPDFNet."""
import sys,time,os
from pathlib import Path
import numpy as np, torch
from torch import nn
import torch.nn.functional as F
sys.path.insert(0,str(Path(__file__).parent.parent/'conv_eval'))
from train import load,batch,stft,inverse
ROOT=Path(__file__).parent; LO=6; HI=63; B=HI-LO; H=80; N=160
class Compact(nn.Module):
 def __init__(self,width=48,ch=8):
  super().__init__();self.width=width;self.ch=ch
  self.conv=nn.Sequential(nn.Conv1d(2,ch,5,padding=2),nn.SiLU(),nn.Conv1d(ch,ch,5,stride=2,padding=2),nn.SiLU())
  self.proj=nn.Linear(ch*29,width);self.enc=nn.GRU(width,width,batch_first=True);self.mask=nn.Linear(width,B);self.dec=nn.GRU(width,width,batch_first=True);self.df=nn.Linear(width,B*5)
  nn.init.zeros_(self.mask.weight);nn.init.constant_(self.mask.bias,1.5);nn.init.zeros_(self.df.weight);nn.init.zeros_(self.df.bias)
 def coefficients(self,x):
  z=x[:,:,LO:HI];log=(z.abs()+1e-4).log();mean=log.mean(-1,keepdim=True);inp=torch.stack([(log-mean).clamp(-8,8),log.clamp(-10,4)],dim=2);b,t=log.shape[:2]
  f=self.conv(inp.reshape(b*t,2,B)).reshape(b,t,-1);h,_=self.enc(torch.tanh(self.proj(f)));m=.08+.92*self.mask(h).sigmoid();d,_=self.dec(h);q=self.df(d).reshape(b,t,B,5).tanh();return m,q
 def apply(self,x,m,q):
  z=x[:,:,LO:HI];cur=m*z;y=torch.complex(1+.25*q[...,0],.25*q[...,1])*cur
  for i in (1,2):
   prev=F.pad(cur,(0,0,i,0))[:,:z.shape[1]];g=torch.complex(.20*q[...,2],.20*q[...,3]) if i==1 else .20*q[...,4];y=y+g*prev
  return F.pad(y,(LO,N//2+1-HI))
 def forward(self,x):return self.apply(x,*self.coefficients(x))
def comp(z):return z*z.abs().clamp_min(1e-6).pow(-.7)
def objective(model,x,s,weight):
 n=x-s;m,q=model.coefficients(x);ps=model.apply(s,m,q);pn=model.apply(n,m,q);y=ps+pn
 a=(comp(y)-comp(s)).abs().square().mean();b=(comp(ps)-comp(s)).abs().square().mean();c=pn.abs().square().mean()/(n.abs().square().mean()+1e-6)
 return a+weight*b+.015*c,(a.item(),b.item(),c.item())
def main():
 torch.set_num_threads(2);torch.manual_seed(20261211);train=load('train');dev=load('dev');print('corpus',len(train),len(dev),flush=True)
 val=[batch(dev,np.random.default_rng(100+i),b=8) for i in range(2)]
 for width,ch in [(48,8),(32,8)]:
  model=Compact(width,ch);p=sum(a.numel() for a in model.parameters());print('model',width,ch,p,flush=True);opt=torch.optim.AdamW(model.parameters(),lr=.002);rng=np.random.default_rng(20261211);best=float('inf');t=time.time();weight=.9
  with (ROOT/f'train_{width}.csv').open('w',buffering=1) as f:
   f.write('step,train_loss,dev_loss,dev_recon,dev_preserve,dev_noise_ratio,seconds\n')
   for step in range(1,int(os.getenv('STEPS','300'))+1):
    x,s=batch(train,rng,b=8);opt.zero_grad();loss,_=objective(model,x,s,weight);loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),3);opt.step()
    if step==1 or step%50==0:
     with torch.no_grad():
      vs=[objective(model,x,s,weight) for x,s in val];v=np.mean([x[0].item() for x in vs]);parts=np.mean([x[1] for x in vs],axis=0)
     f.write(','.join(map(str,[step,loss.item(),v,*parts,time.time()-t]))+'\n');print(width,step,v,flush=True)
     if v<best:
      best=v;torch.save(dict(state=model.state_dict(),width=width,ch=ch,params=p,step=step,dev_loss=v),ROOT/f'compact_{width}.pt')
if __name__=='__main__':main()
