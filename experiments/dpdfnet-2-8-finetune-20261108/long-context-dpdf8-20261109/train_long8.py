#!/usr/bin/env python3
"""DPDFNet-8 training with continuous 30-60 s episodes and carried recurrent state.

One optimizer update covers an ENTIRE passage. The model runs frame-by-frame
without resetting state between truncated-BPTT chunks. Gradients are detached
between chunks to bound memory, accumulated across chunks, and applied once per
passage. Neither acoustic training loss nor number of updates selects the final
model; independent 8-speaker/5-SNR capped WRR is required after each milestone.
"""
import argparse,hashlib,json,os,random,time
from pathlib import Path
import numpy as np
import torch
import torch.nn.functional as F
from torch.utils.checkpoint import checkpoint as activation_checkpoint
from long_mixtures import LongMixtureDataset,SNRS,SNRS_WEIGHTS
from suppression_policy import SNR_WEIGHTS
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent/'DPDFNet-main'))
from onnx_model.dpdfnet_8khz import DPDFNet8KHz
from model.utils import vorbis_window

FS=8000;HOP=80;DELAY=4


def hash_file(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(1<<20),b''):h.update(block)
    return h.hexdigest()


def spectra(x):
    if x.ndim!=2 or x.shape[0]!=1:raise ValueError('Expected [1,samples]')
    w=vorbis_window(160).to(x.device)
    c=torch.stft(x,160,hop_length=HOP,window=w,center=True,pad_mode='reflect',return_complex=True)
    return torch.view_as_real(c.transpose(1,2).contiguous())


def loss_for_spectra(pred,ref,previous_strength=None):
    """Speech/consonant-band/onset-weighted waveform-spectrum surrogate, not WRR."""
    if pred.shape!=ref.shape or pred.shape[-2:]!=(81,2):
        raise ValueError('Spectral frame alignment error')
    strength=torch.linalg.vector_norm(ref.detach(),dim=-1).mean(dim=-1).squeeze(0)
    limit=strength.max().clamp_min(1e-7)
    weights=torch.where(strength>.06*limit,3.,.3)
    previous=torch.cat((strength.new_zeros(1) if previous_strength is None else previous_strength.view(1),strength[:-1]))
    onsets=(strength>.12*limit)&(previous<=.12*limit)
    weights=weights+2.*onsets.float()
    freqs=torch.arange(81,device=ref.device)*50.
    band_weight=1.+.45*((freqs>=600)&(freqs<=3100)).float()
    w=weights[None,:,None]*band_weight[None,None,:]
    complex_err=(pred-ref).abs().mean(dim=-1)
    magnitudes=torch.linalg.vector_norm(pred,dim=-1)
    target=torch.linalg.vector_norm(ref,dim=-1)
    return ((complex_err + .5*(magnitudes-target).abs())*w).mean()


def streaming_forward_frames(model, frames, state, checkpoint_frames=0, checkpoint_prefix_frames=None):
    """Causal forward over [1,T,81,2]; optional memory checkpoints do NOT detach state.

    Only outer TBPTT boundaries detach gradients. This distinction is necessary:
    checkpoint segments recompute activations during backward while preserving
    recurrent credit assignment across the full outer gradient window.
    """
    if frames.ndim != 4 or frames.shape[0] != 1 or frames.shape[-2:] != (81, 2):
        raise ValueError(f'Invalid streaming spectrogram shape: {tuple(frames.shape)}')
    if checkpoint_frames < 0 or (checkpoint_prefix_frames is not None and checkpoint_prefix_frames < 0):
        raise ValueError('checkpoint sizes must be nonnegative')

    def run_segment(part, previous):
        outputs=[]
        current=previous
        for t in range(part.shape[1]):
            y,current=model(part[:,t:t+1]*float(model.wnorm),current)
            outputs.append(y.squeeze(1))
        return torch.stack(outputs,dim=1),current

    if not checkpoint_frames:
        return run_segment(frames,state)
    outputs=[]
    boundary=frames.shape[1] if checkpoint_prefix_frames is None else min(
        int(checkpoint_prefix_frames),frames.shape[1])
    # Checkpoint only the earliest frames if requested. Late frames keep
    # activations, reducing recomputation; gradient still flows through both.
    for start in range(0,boundary,checkpoint_frames):
        part=frames[:,start:min(start+checkpoint_frames,boundary)]
        out,state=activation_checkpoint(run_segment,part,state,use_reentrant=False,
                                        preserve_rng_state=False)
        outputs.append(out)
    if boundary < frames.shape[1]:
        out,state=run_segment(frames[:,boundary:],state)
        outputs.append(out)
    return torch.cat(outputs,dim=1),state


def train_one_long_passage(model,optimizer,noisy,clean,tbptt_frames,grad_tail_frames=None,loss_function=None,activation_checkpoint_frames=0,activation_checkpoint_prefix_frames=None):
    """Streaming state persists across *entire* clip; one step per clip."""
    if len(noisy)!=len(clean) or len(noisy)%HOP:raise ValueError('Invalid clip length')
    if tbptt_frames<8:raise ValueError('BPTT must exceed 4-frame model delay')
    if activation_checkpoint_frames<0:raise ValueError('Invalid activation checkpoint segment')
    if loss_function is None:
        loss_function = loss_for_spectra
    model.eval() # CEVA export has fused convolution and batch norm.
    device=next(model.parameters()).device
    with torch.no_grad():
        ns=spectra(torch.as_tensor(noisy,dtype=torch.float32,device=device).reshape(1,-1))
        cs=spectra(torch.as_tensor(clean,dtype=torch.float32,device=device).reshape(1,-1))
    if ns.shape!=cs.shape:raise ValueError('Spectrum alignment')
    state=model.initial_state(device=ns.device)
    optimizer.zero_grad(set_to_none=True)
    total_frames=ns.shape[1]
    grad_start=0 if grad_tail_frames is None else max(0,total_frames-int(grad_tail_frames))
    nscored=total_frames-max(DELAY,grad_start)
    if nscored<1:raise ValueError('No trainable frames')
    aggregate=0.; frame_count=0; boundaries=[]
    if grad_start:
        # Long unmodified acoustic context primes the recurrent state. Only
        # gradients from the chosen tail are backpropagated on CPU.
        with torch.no_grad():
            for k in range(grad_start):
                _,state=model(ns[:,k:k+1]*float(model.wnorm),state)
        state=state.detach()
    for start in range(grad_start,total_frames,tbptt_frames):
        stop=min(start+tbptt_frames,total_frames)
        pred,state=streaming_forward_frames(
            model,ns[:,start:stop],state,checkpoint_frames=activation_checkpoint_frames,
            checkpoint_prefix_frames=activation_checkpoint_prefix_frames)
        first=max(DELAY,start,grad_start)
        if first<stop:
            output=pred[:,first-start:]
            reference=cs[:,first-DELAY:stop-DELAY]*float(model.wnorm)
            assert output.shape==reference.shape
            previous=None
            if first-DELAY>0:
                preceding=cs[:,first-DELAY-1:first-DELAY]*float(model.wnorm)
                previous=torch.linalg.vector_norm(preceding,dim=-1).mean()
            loss=loss_function(output,reference,previous)
            count=stop-first
            # A single full-passage update: weight each TBPTT component by its
            # actual number of scored frames, NOT by the number of chunks.
            (loss*count/nscored).backward()
            aggregate+=float(loss.detach())*count/nscored
            frame_count+=count
        boundaries.append((start,stop))
        state=state.detach()  # preserve acoustic context; truncate gradients only
    if frame_count!=nscored:raise AssertionError('Incomplete frame coverage')
    grad=torch.nn.utils.clip_grad_norm_((p for p in model.parameters() if p.requires_grad),2.0)
    if not torch.isfinite(grad):raise ValueError('Nonfinite gradient')
    optimizer.step()
    return {'loss':aggregate,'grad_norm':float(grad),'frames_processed':total_frames,'frames_scored':frame_count,
            'tbptt_chunks':len(boundaries),'state_resets':1,'optimizer_updates':1, 'warmup_frames':grad_start,
            'temporal_gradient_horizon_frames':int(tbptt_frames),
            'activation_checkpoint_frames':int(activation_checkpoint_frames),
            'activation_checkpoint_prefix_frames':activation_checkpoint_prefix_frames}


def main():
    a=argparse.ArgumentParser()
    a.add_argument('--pretrained',type=Path,required=True)
    a.add_argument('--manifest',type=Path,required=True)
    a.add_argument('--output',type=Path,required=True)
    a.add_argument('--steps',type=int,default=1,help='Total number of full-passage optimizer updates')
    a.add_argument('--clip-seconds',type=float,default=30.,help='Continuous audio passage duration (30 or 60 recommended)')
    a.add_argument('--tbptt-seconds',type=float,default=1.,help='Truncated gradient window; state persists between windows')
    a.add_argument('--grad-tail-seconds',type=float,default=None,help='CPU option: full preceding passage as stateful no-grad context, then train only on final seconds')
    a.add_argument('--activation-checkpoint-frames',type=int,default=0,help='Memory-efficient recompute segments INSIDE gradient windows; does not truncate gradients')
    a.add_argument('--activation-checkpoint-prefix-frames',type=int,default=None,help='Limit recomputation to first N frames of every TBPTT window; keeps late activations')
    a.add_argument('--threads',type=int,default=1)
    a.add_argument('--lr',type=float,default=3e-6,help='Conservative LR from recovered stock weights')
    a.add_argument('--seed',type=int,default=20261109)
    a.add_argument('--resume',type=Path)
    args=a.parse_args()
    if not 0<args.tbptt_seconds<=args.clip_seconds:raise ValueError('Invalid BPTT window')
    if args.clip_seconds<5.:raise ValueError('Production clips must be at least 5 seconds')
    if args.grad_tail_seconds is not None and not 0<args.grad_tail_seconds<=args.clip_seconds:
        raise ValueError('Gradient tail must be positive and no longer than the passage')
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed);np.random.seed(args.seed);random.seed(args.seed)
    loaded=torch.load(args.pretrained,map_location='cpu',weights_only=False)
    if loaded.get('missing')!=['erb_fb','erb_inv_fb','stft.w','istft.w_inv','istft_norm.w_inv','enc.lsnr_fc.0.weight','enc.lsnr_fc.0.bias']:
        raise ValueError('Unexpected recovery provenance')
    model=DPDFNet8KHz(dprnn_num_blocks=8)
    model.load_state_dict(loaded['state_dict'],strict=True)
    for p in model.enc.lsnr_fc.parameters():p.requires_grad_(False)
    optimizer=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=args.lr)
    ds=LongMixtureDataset(args.manifest,clip_s=args.clip_seconds,seed=args.seed)
    args.output.mkdir(parents=True,exist_ok=True)
    initial_hash=hash_file(args.pretrained);manifest_hash=hash_file(args.manifest)
    conf={'clip_seconds':args.clip_seconds,'tbptt_seconds':args.tbptt_seconds,'lr':args.lr,'seed':args.seed,
          'blocks':8,'source_hash':initial_hash,'manifest_hash':manifest_hash,
          'grad_tail_seconds':args.grad_tail_seconds,
          **({'activation_checkpoint_frames':args.activation_checkpoint_frames,
              'activation_checkpoint_prefix_frames':args.activation_checkpoint_prefix_frames} if args.activation_checkpoint_frames else {}),
          'snr_sampling_weights':{str(int(snr)):float(weight) for snr,weight in zip(SNRS,SNRS_WEIGHTS)},
          'wrr_selection_weights':{str(k):float(v) for k,v in SNR_WEIGHTS.items()}}
    start=0;history=[]
    if args.resume:
        r=torch.load(args.resume,map_location='cpu',weights_only=False)
        if r.get('config')!=conf:raise ValueError('Training regimen/provenance mismatch: begin a separate experiment')
        model.load_state_dict(r['state_dict'],strict=True)
        optimizer.load_state_dict(r['optimizer'])
        history=list(r['history']);start=int(r['step'])
    for step in range(start,args.steps):
        t=time.monotonic()
        noisy,clean,snr,speaker=ds[step]
        tail=None if args.grad_tail_seconds is None else int(round(args.grad_tail_seconds*100))
        row=train_one_long_passage(model,optimizer,noisy,clean,int(round(args.tbptt_seconds*100)),tail,
                                   activation_checkpoint_frames=args.activation_checkpoint_frames,
                                   activation_checkpoint_prefix_frames=args.activation_checkpoint_prefix_frames)
        row.update(step=step+1,clip_seconds=args.clip_seconds,tbptt_seconds=args.tbptt_seconds,
                   snr_db=float(snr),speaker=speaker,elapsed_seconds=round(time.monotonic()-t,2))
        history.append(row)
        save={'config':conf,'step':step+1,'state_dict':model.state_dict(),'optimizer':optimizer.state_dict(),
              'history':history,'checkpoint_selection':'Unselected: must pass 40-condition held-out WRR evaluation',
              'validation_objective':'WRR [5%,35%,35%,20%,5%] at SNR [-10,-5,0,+5,+10] dB',
              'update_semantics':'1 step = 1 full continuous clip; recurrent state detached, not reset, at TBPTT boundaries'}
        tmp=args.output/'last.pt.tmp'
        torch.save(save,tmp);os.replace(tmp,args.output/'last.pt')
        with (args.output/'history.jsonl').open('a') as fh:fh.write(json.dumps(row)+'\n')
        print(json.dumps(row),flush=True)

if __name__=='__main__':main()