#!/usr/bin/env python3
"""CPU/MPS/CUDA fine tuning of recovered *official* CEVA streaming DPDFNet.

Immutable ONNX conversion is independently verified; forward exactly matches ONNX.
Training uses differentiable complex/magnitude STFT loss with speech/onset weighting.
Held-out WRR remains the sole *checkpoint selection* metric after it is computed;
this training-stage checkpoint is NEVER designated as the best-WRR model.

Run for --steps and save an auditable PyTorch optimizer checkpoint.
"""
import argparse,sys,time,json,hashlib,random,os
from pathlib import Path
import numpy as np
import torch
from torch import nn

sys.path.insert(0,str(Path(__file__).resolve().parent / 'DPDFNet-main'))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from onnx_model.dpdfnet_8khz import DPDFNet8KHz
from mixtures import MixtureDataset
from onnx_model.infer_dpdfnet_onnx import vorbis_window

FS=8000
HOP=80
DELAY=4 # Official CEVA ONNX offline ISTFT removes 2*window=320 samples (4 hops).


def get_spectra(audio):
    win=torch.as_tensor(vorbis_window(160).copy(),device=audio.device,dtype=audio.dtype)
    sig=torch.stft(audio,n_fft=160,hop_length=HOP,win_length=160,window=win,
                   center=True,pad_mode='reflect',return_complex=True)
    return torch.view_as_real(sig.transpose(1,2).contiguous())


def run_stream(model,noisy,clean,frames):
    assert noisy.ndim==2 and noisy.shape[0]==1 and clean.shape==noisy.shape
    assert noisy.shape[1]==frames*HOP
    input_spec=get_spectra(noisy)
    target_spec=get_spectra(clean)
    state=model.initial_state(device=noisy.device)
    pred=[]
    for t in range(frames+1):
        x=input_spec[:,t:t+1,:,:]*float(model.wnorm)
        y,state=model(x,state)
        pred.append(y.squeeze(1))
    pred=torch.stack(pred,dim=1)
    # DPDF's 40 ms causal latency means output spectral frame j
    # corresponds to target frame j-4, consistent with official postprocess.
    gt=target_spec[:,:pred.shape[1]-DELAY,:,:]*float(model.wnorm)
    y=pred[:,DELAY:,:,:]
    if gt.shape!=y.shape:raise RuntimeError('Time-alignment failure')
    freq=torch.arange(81,device=y.device)*50.0
    high=((freq>=600)&(freq<=3100)).float()*0.45 +1.0
    ref_mag=torch.sqrt(gt[...,0].square()+gt[...,1].square()+1e-10)
    got_mag=torch.sqrt(y[...,0].square()+y[...,1].square()+1e-10)
    # Weak speech, onset and final consonants have larger contribution than silence.
    ref_strength=ref_mag.mean(dim=-1).detach()
    max_ref=ref_strength.amax(dim=1,keepdim=True).clamp_min(1e-7)
    speech_weight=torch.where(ref_strength>.06*max_ref,3.0,0.3)
    prev=torch.nn.functional.pad(ref_strength[:,:-1],(1,0))
    onsets=(ref_strength>.12*max_ref)&(prev<=.12*max_ref)
    speech_weight=speech_weight+2.0*onsets.float()
    w=(speech_weight.unsqueeze(-1)*high[None,None,:])
    loss_complex=(torch.abs(y-gt).mean(dim=-1)*w).mean()
    loss_mag=(torch.abs(got_mag-ref_mag)*w).mean()
    return loss_complex+0.5*loss_mag,{'complex':float(loss_complex.detach()),'mag':float(loss_mag.detach()),'onsets':int(onsets.sum())}


def sha(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for chunk in iter(lambda:f.read(1<<20),b''):h.update(chunk)
 return h.hexdigest()


def main():
 p=argparse.ArgumentParser()
 p.add_argument('--blocks',type=int,choices=[2,8],required=True)
 p.add_argument('--initial',type=Path,required=True)
 p.add_argument('--manifest',type=Path,required=True)
 p.add_argument('--output',type=Path,required=True)
 p.add_argument('--steps',type=int,default=10)
 p.add_argument('--frames',type=int,default=32)
 p.add_argument('--threads',type=int,default=1)
 p.add_argument('--lr',type=float,default=3e-5)
 p.add_argument('--seed',type=int,default=20261109)
 p.add_argument('--resume',type=Path)
 args=p.parse_args();torch.set_num_threads(args.threads)
 torch.manual_seed(args.seed);np.random.seed(args.seed);random.seed(args.seed)
 initial=torch.load(args.initial,map_location='cpu',weights_only=False)
 if initial['missing']!=['erb_fb','erb_inv_fb','stft.w','istft.w_inv','istft_norm.w_inv','enc.lsnr_fc.0.weight','enc.lsnr_fc.0.bias']:
  raise RuntimeError('Unexpected missing parameters in recovered model')
 model=DPDFNet8KHz(dprnn_num_blocks=args.blocks)
 model.load_state_dict(initial['state_dict'],strict=True)
 model.eval() # All BN fused into Convs must remain eval with fixed stats.
 # Auxiliary SNR head was not exported in ONNX and does not influence audio.
 for param in model.enc.lsnr_fc.parameters():param.requires_grad_(False)
 optim=torch.optim.AdamW([q for q in model.parameters() if q.requires_grad],lr=args.lr)
 corpus=MixtureDataset(args.manifest,'train',args.steps,args.frames*.01,20.03,args.seed)
 args.output.mkdir(exist_ok=True,parents=True)
 start=0;log=[]
 if args.resume:
  state=torch.load(args.resume,map_location='cpu',weights_only=False)
  if state['source_sha256']!=sha(args.initial) or state['manifest_sha256']!=sha(args.manifest) or state['blocks']!=args.blocks or state['frames']!=args.frames:
   raise ValueError('Resume provenance mismatch')
  model.load_state_dict(state['state_dict']);optim.load_state_dict(state['optimizer']);start=state['step'];log=state['history']
 t0=time.monotonic()
 for i in range(start,args.steps):
  # Each update uses a different deterministic source passage, noise mix and SNR.
  noisy,clean,snr=corpus[i]
  noisy=torch.tensor(np.ascontiguousarray(noisy)).view(1,-1)
  clean=torch.tensor(np.ascontiguousarray(clean)).view(1,-1)
  optim.zero_grad(set_to_none=True)
  loss,components=run_stream(model,noisy,clean,args.frames)
  if not torch.isfinite(loss):raise ValueError('Nonfinite loss')
  loss.backward()
  grad=torch.nn.utils.clip_grad_norm_(model.parameters(),2.)
  if not torch.isfinite(grad):raise ValueError('Nonfinite gradient')
  optim.step()
  row={'step':i+1,'blocks':args.blocks,'loss':float(loss.detach()),'SNR_dB':float(snr),'grad_norm':float(grad),'time_s':round(time.monotonic()-t0,2), **components}
  log.append(row)
  print(json.dumps(row),flush=True)
  # Atomic save; training-stage checkpoint *not* chosen by WRR.
  checkpoint={'state_dict':model.state_dict(),'optimizer':optim.state_dict(),'step':i+1,'blocks':args.blocks,'frames':args.frames,
              'source_sha256':sha(args.initial),'manifest_sha256':sha(args.manifest),'history':log,
              'checkpoint_selection':'Not yet WRR scored; training step only',
              'loss':'Complex L1 + 0.5 magnitude L1, speech/onset/frequency-weighted; no dry-signal mix; BN eval'}
  staging=args.output/'last.tmp'
  torch.save(checkpoint,staging);os.replace(staging,args.output/'last.pt')
 (args.output/'history.json').write_text(json.dumps(log,indent=2))

if __name__=='__main__':main()