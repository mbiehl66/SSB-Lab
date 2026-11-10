#!/usr/bin/env python3
"""Memory-bounded *exact* 200-frame reverse-mode BPTT for DPDFNet-8.

Preserves a full 30 s causal context, replays only its final 200 10-ms frames.
Forward states are saved without autograd, then reconstructed one frame at a
time in reverse order, propagating the state cotangent backwards. No state
or gradient detach occurs inside the 200-frame gradient window. This is the
reverse-recomputation formulation of full BPTT, not independent frame loss.

The reference-weighted acoustic surrogate matches train_long8.loss_for_spectra.
Original recovered stock checkpoint remains immutable and is the start state.
This is a NEW experiment (not an optimizer resume from old step 1).
"""
import argparse, json, os, resource, sys, time
from pathlib import Path
import torch, numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from train_long8 import DPDFNet8KHz, hash_file, spectra, loss_for_spectra, DELAY, HOP
from long_mixtures import LongMixtureDataset, SNRS,SNRS_WEIGHTS
from suppression_policy import SNR_WEIGHTS


def frame_weights(reference, previous_strength=None):
    """Return weights as in loss_for_spectra, with one global window maximum."""
    with torch.no_grad():
        strength=torch.linalg.vector_norm(reference,dim=-1).mean(dim=-1).squeeze(0)
        limit=strength.max().clamp_min(1e-7)
        w=torch.where(strength>.06*limit,3.,.3)
        previous=torch.cat((strength.new_zeros(1) if previous_strength is None else previous_strength.reshape(1),strength[:-1]))
        onsets=(strength>.12*limit)&(previous<=.12*limit)
        w=w+2.*onsets.float()
        f=torch.arange(81,device=reference.device)*50.
        band_weight=1.+.45*((f>=600)&(f<=3100)).float()
        return w[None,:,None]*band_weight[None,None,:]


def local_loss(output, ref, weights, total_frames):
    # [1,1,81,2] times [1,1,81], exactly the per-frame contribution to
    # loss_for_spectra evaluated on the full 200-frame output.
    complex_err=(output-ref).abs().mean(dim=-1)
    magnitudes=torch.linalg.vector_norm(output,dim=-1)
    target=torch.linalg.vector_norm(ref,dim=-1)
    return ((complex_err+.5*(magnitudes-target).abs())*weights).mean()/total_frames


def reverse_adjoint_bptt(model, frames, state, per_frame_loss, progress=None):
    """Exact reverse-mode gradient through ALL frames while keeping O(1)-frame graph.

    per_frame_loss(y,t) is a scalar with its desired full-window coefficient.
    No optimizer.step is called; accumulated parameter.grad retains the sum.
    """
    assert frames.shape[0]==1 and frames.shape[2:]==(81,2)
    states=[state.detach().clone()]
    with torch.no_grad():
        for t in range(frames.shape[1]):
            _,current=model(frames[:,t:t+1]*float(model.wnorm),states[-1])
            states.append(current.detach().clone())
    if progress:progress('recorded_states',0)
    incoming=torch.zeros_like(states[-1])
    accumulated=0.
    for t in range(frames.shape[1]-1,-1,-1):
        st=states[t].detach().requires_grad_(True)
        y,following=model(frames[:,t:t+1]*float(model.wnorm),st)
        loss=per_frame_loss(y,t)
        if not torch.isfinite(loss): raise ValueError(f'Nonfinite frame loss at {t}')
        torch.autograd.backward((loss,following),(None,incoming))
        if st.grad is None:raise RuntimeError('No gradient to previous recurrent state')
        incoming=st.grad.detach()
        accumulated+=float(loss.detach())
        if progress and (t%40==0 or t==frames.shape[1]-1):progress('backward',t)
    return {'loss':accumulated, 'state_gradient_norm':float(incoming.norm()),
            'frames_gradient_connected':len(states)-1, 'state_resets_inside_gradient_window':0}


def train(a):
    torch.set_num_threads(a.threads)
    torch.manual_seed(a.seed);np.random.seed(a.seed)
    ckpt=torch.load(a.pretrained,map_location='cpu',weights_only=False)
    model=DPDFNet8KHz(dprnn_num_blocks=8)
    model.load_state_dict(ckpt['state_dict'],strict=True)
    model.eval()
    if a.trainable=='decoder':
        allowed=('erb_dec.emb_gru.gru.1.grucell.','df_dec.df_gru.gru.1.grucell.')
        for name,p in model.named_parameters():p.requires_grad_(name.startswith(allowed))
    else:
        for p in model.enc.lsnr_fc.parameters():p.requires_grad_(False)
    opt=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=a.lr)
    total_trainable=sum(p.numel() for p in model.parameters() if p.requires_grad)
    source_hash=hash_file(a.pretrained);manifest_hash=hash_file(a.manifest)
    ds=LongMixtureDataset(a.manifest,clip_s=30.,seed=a.seed)
    noisy,clean,snr,speaker=ds[0]
    ts=time.monotonic()
    def progress(event,index):
        print(json.dumps({'event':event,'index':index,'elapsed_s':round(time.monotonic()-ts,1),
              'rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}),flush=True)
    progress('start',None)
    with torch.no_grad():
        ns=spectra(torch.as_tensor(noisy,dtype=torch.float32).reshape(1,-1))
        cs=spectra(torch.as_tensor(clean,dtype=torch.float32).reshape(1,-1))
        state=model.initial_state(device=ns.device)
        warmup=ns.shape[1]-200
        for t in range(warmup):
            _,state=model(ns[:,t:t+1]*float(model.wnorm),state)
        state=state.detach()
    progress('after_warmup',warmup)
    first=max(DELAY,warmup)
    ref=cs[:,first-DELAY:ns.shape[1]-DELAY]*float(model.wnorm)
    frames=ns[:,warmup:]
    assert len(frames.shape)==4 and frames.shape[1]==200 and ref.shape==(1,200,81,2)
    previous=torch.linalg.vector_norm((cs[:,first-DELAY-1:first-DELAY]*float(model.wnorm)),dim=-1).mean()
    weights=frame_weights(ref,previous_strength=previous)
    # Cross-check the full-window algebra for a deterministic dummy prediction.
    assert torch.allclose(sum(local_loss(ref[:,t:t+1],ref[:,t:t+1],weights[:,t:t+1],200) for t in range(200)),
                          loss_for_spectra(ref,ref,previous),atol=1e-7)
    opt.zero_grad(set_to_none=True)
    outcome=reverse_adjoint_bptt(model,frames,state,lambda y,t: local_loss(y,ref[:,t:t+1],weights[:,t:t+1],200),progress)
    grad=torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad],2.)
    if not torch.isfinite(grad) or grad==0:raise ValueError('Invalid model parameter gradient')
    opt.step()
    metrics={'optimizer_updates':1,'loss':outcome['loss'],'grad_norm':float(grad),
      'frames_processed':ns.shape[1],'frames_scored':200,
      'gradient_horizon_frames':200,'continuous_context_seconds':30.,
      'warmup_frames':warmup,'trainable_params':total_trainable,'training_scope':a.trainable,
      'speaker':str(speaker),'snr_db':float(snr),'elapsed_seconds':round(time.monotonic()-ts,2),
      'max_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,**outcome}
    config={'method':'recompute_reverse_adjoint_exact_connected_BPTT',
      'training_scope':a.trainable,'starting_weights':'stock DPDFNet-8 recovered from original ONNX',
      'pretrained_sha256':source_hash,'manifest_sha256':manifest_hash,'lr':a.lr,'seed':a.seed,
      'SNR_weights':{str(int(k)):float(v) for k,v in zip(SNRS,SNRS_WEIGHTS)},
      'WRR_selection_weights':{str(k):float(v) for k,v in SNR_WEIGHTS.items()},
      'status':'UNSELECTED; WRR evaluation required before advancement'}
    a.output.mkdir(parents=True,exist_ok=True)
    path=a.output/'step0001.pt';tmp=path.with_suffix('.pt.tmp')
    torch.save({'step':1,'config':config,'state_dict':model.state_dict(),'optimizer':opt.state_dict(),'history':[metrics]},tmp)
    os.replace(tmp,path)
    verify=torch.load(path,map_location='cpu',weights_only=False)
    assert verify['step']==1 and verify['history'][0]['optimizer_updates']==1
    (a.output/'metrics.json').write_text(json.dumps(metrics,indent=2))
    (a.output/'config.json').write_text(json.dumps(config,indent=2))
    print(json.dumps({'event':'complete','checkpoint':str(path),'sha256':hash_file(path),'metrics':metrics}),flush=True)
    return path

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--pretrained',type=Path,default=Path('models/recovered8.pt'))
    p.add_argument('--manifest',type=Path,default=Path('data/manifest.json'))
    p.add_argument('--output',type=Path,default=Path('runs/adjoint_two_second_stock_20261109'))
    p.add_argument('--trainable',choices=['full','decoder'],default='full')
    p.add_argument('--threads',type=int,default=1)
    p.add_argument('--seed',type=int,default=20261109)
    p.add_argument('--lr',type=float,default=3e-6)
    train(p.parse_args())