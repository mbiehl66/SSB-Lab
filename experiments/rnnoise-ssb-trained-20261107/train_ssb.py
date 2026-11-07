#!/usr/bin/env python3
"""Train a new, genuine RNNoise neural gain model for SSB audio.
NOT a fine-tuned stock checkpoint: supplied wheel provides only compiled model.
Usage: python train_ssb.py --epochs 6 [--limit-train 64]
"""
from pathlib import Path
import argparse,json,time,os
import numpy as np
import torch
from torch.utils.data import DataLoader,Dataset
ROOT=Path(__file__).parent
import sys
RN=Path('/mnt/data/rn_rnd/rnnoise-main/torch/rnnoise');sys.path.insert(0,str(RN))
from rnnoise import RNNoise

class F32Dataset(Dataset):
    def __init__(self, path, window=200, limit_sequences=None):
        a=np.memmap(path,dtype=np.float32,mode='r')
        assert a.size%(98*2000)==0,(a.size,'incomplete data')
        a=a.reshape(-1,2000,98)
        if limit_sequences:a=a[:limit_sequences]
        assert 2000%window==0
        self.a=a.reshape(-1,window,98)
    def __len__(self):return len(self.a)
    def __getitem__(self,i):
        x=np.asarray(self.a[i],dtype=np.float32)
        return torch.from_numpy(x[:,:65].copy()),torch.from_numpy(x[:,65:97].copy()),torch.from_numpy(x[:,97:].copy())

def loss_fn(g,v,ref,rv, onset_weight=3.0, high_weight=1.5):
    # Official native targets offset by 3:-1 after two valid convolutions.
    ref=ref[:,3:-1,:];rv=rv[:,3:-1,:]
    mask=(ref+1).clamp(max=1,min=0)
    target=ref.clamp(min=0)
    target=target*torch.tanh(8*target)**2
    vprev=torch.cat((rv[:,0:1,:],rv[:,:-1,:]),dim=1)
    transitions=(rv>.5)&(vprev<.5)
    # Deliberate onset preservation for first 6 frames (60 ms).
    onset=torch.zeros_like(rv)
    for lag in range(6):
        if lag==0:onset+=transitions.float()
        else:onset[:,lag:,:]+=transitions[:,:-lag,:].float()
    onset=onset.clamp(max=1)
    # 600-3100 Hz in Xiph 32 ERB bands (band 6 through 17)
    weights=torch.ones((1,1,32),dtype=torch.float32,device=g.device)
    weights[:,:,6:18]=high_weight
    e=g.clamp(min=1e-5).pow(.25)-target.pow(.25)
    gainloss=((1+5*rv)*mask*(1+(onset_weight-1)*onset)*e.square()*weights).mean()
    vadloss=(torch.abs(2*rv-1)*(-rv*torch.log(.01+v)-(1-rv)*torch.log(1.01-v))).mean()
    return gainloss+.001*vadloss, gainloss.detach(),vadloss.detach(),onset.detach().mean()

def main():
    p=argparse.ArgumentParser();p.add_argument('--epochs',type=int,default=6);p.add_argument('--limit-train',type=int,default=0);p.add_argument('--cond',type=int,default=32);p.add_argument('--gru',type=int,default=64);p.add_argument('--batch',type=int,default=24);p.add_argument('--window',type=int,default=200);p.add_argument('--lr',type=float,default=.002);args=p.parse_args()
    torch.set_num_threads(2)
    torch.manual_seed(20261107);np.random.seed(20261107)
    train=F32Dataset(ROOT/'train_features.f32',args.window,args.limit_train)
    val=F32Dataset(ROOT/'val_features.f32',args.window)
    dl=DataLoader(train,batch_size=args.batch,shuffle=True,num_workers=0,drop_last=False,generator=torch.Generator().manual_seed(20261107))
    vl=DataLoader(val,batch_size=args.batch,shuffle=False,num_workers=0)
    model=RNNoise(cond_size=args.cond,gru_size=args.gru)
    opt=torch.optim.AdamW(model.parameters(),lr=args.lr)
    history=[]; t0=time.monotonic()
    (ROOT/'checkpoints').mkdir(exist_ok=True)
    for ep in range(1,args.epochs+1):
        model.train();train_loss=[];onset_frac=[]
        for x,ref,rv in dl:
            opt.zero_grad(set_to_none=True)
            g,v,_=model(x)
            l,lg,lv,f=loss_fn(g,v,ref,rv)
            if not torch.isfinite(l):raise ValueError('nonfinite loss')
            l.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),5)
            opt.step();train_loss.append(float(l.detach()));onset_frac.append(float(f))
        model.eval();v_loss=[]
        with torch.inference_mode():
            for x,ref,rv in vl:
                g,v,_=model(x)
                l,*_=loss_fn(g,v,ref,rv)
                v_loss.append(l.item())
        record={'epoch':ep,'training_loss':float(np.mean(train_loss)),'validation_loss':float(np.mean(v_loss)),'onset_fraction':float(np.mean(onset_frac)),'wall_seconds':round(time.monotonic()-t0,2)}
        history.append(record)
        torch.save({'model_args':(),'model_kwargs':{'cond_size':args.cond,'gru_size':args.gru},'state_dict':model.state_dict(),'epoch':ep,'train_config':vars(args),'history':history},ROOT/'checkpoints'/f'rnnoise_ssb_epoch{ep:02d}.pth')
        (ROOT/'training_history.json').write_text(json.dumps(history,indent=2))
        print(json.dumps(record),flush=True)
    best=min(history,key=lambda d:d['validation_loss'])
    (ROOT/'best_checkpoint.txt').write_text(f'rnnoise_ssb_epoch{best["epoch"]:02d}.pth\n')
    print('BEST',best,flush=True)
if __name__=='__main__':main()