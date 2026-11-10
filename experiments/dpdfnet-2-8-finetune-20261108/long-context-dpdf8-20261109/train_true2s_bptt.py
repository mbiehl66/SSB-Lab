#!/usr/bin/env python3
"""One matched DPDFNet-8 long-context update with true 2-second temporal BPTT.

All old ablation runs used 1s gradient detach intervals. This controlled
experiment uses the IDENTICAL second training passage and original loss,
optimizer and weights, with 200 consecutive frames in one connected graph.
Activation checkpoints at 20 frames recompute but do NOT detach recurrence.
"""
import argparse,hashlib,json,os,time,resource
from pathlib import Path
import numpy as np
import torch
from train_long8 import train_one_long_passage,hash_file,DPDFNet8KHz
from long_mixtures import LongMixtureDataset,SNRS,SNRS_WEIGHTS
from suppression_policy import SNR_WEIGHTS


def run(args):
    if args.output.exists() and any(args.output.iterdir()):
        raise FileExistsError('Refusing to overwrite nonempty experimental run')
    torch.set_num_threads(args.threads)
    if args.device=='cuda' and not torch.cuda.is_available():
        raise RuntimeError('CUDA requested but not available; do not silently substitute CPU')
    if args.device=='mps' and not torch.backends.mps.is_available():
        raise RuntimeError('MPS requested but not available; no silent fallback')
    torch.manual_seed(20261109)
    prior=torch.load(args.fork,map_location='cpu',weights_only=False)
    pconf=prior['config']
    for key,expected in {'blocks':8,'clip_seconds':30.,'tbptt_seconds':1.,
                         'grad_tail_seconds':2.,'lr':3e-6,'seed':20261109,
                         'source_hash':hash_file(args.initial),
                         'manifest_hash':hash_file(args.manifest)}.items():
        if pconf.get(key)!=expected:
            raise ValueError(f'Parent setup {key}: {pconf.get(key)!r} != {expected!r}')
    if prior['step']!=1:raise ValueError('This ablation MUST fork from preserved step 1')
    if pconf['wrr_selection_weights']!={str(k):float(v) for k,v in SNR_WEIGHTS.items()}:
        raise ValueError('SNR checkpoint selection weights changed')
    if pconf['snr_sampling_weights']!={str(int(k)):float(v) for k,v in zip(SNRS,SNRS_WEIGHTS)}:
        raise ValueError('SNR training sampling weights changed')
    model=DPDFNet8KHz(dprnn_num_blocks=8)
    model.load_state_dict(prior['state_dict'],strict=True)
    model=model.to(args.device)
    for par in model.enc.lsnr_fc.parameters():par.requires_grad_(False)
    optimizer=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=pconf['lr'])
    optimizer.load_state_dict(prior['optimizer'])
    for values in optimizer.state.values():
        for key,val in values.items():
            if torch.is_tensor(val):values[key]=val.to(args.device)
    ds=LongMixtureDataset(args.manifest,clip_s=30.,seed=20261109)
    noisy,clean,snr,speaker=ds[prior['step']]
    start=time.monotonic()
    metrics=train_one_long_passage(model,optimizer,noisy,clean,tbptt_frames=200,
                                  grad_tail_frames=200,activation_checkpoint_frames=50,
                                  activation_checkpoint_prefix_frames=100)
    elapsed=time.monotonic()-start
    metrics.update({'speaker':str(speaker),'snr_db':float(snr),'elapsed_seconds':round(elapsed,2),
                    'absolute_step':2,'parent_step':1,'peak_rss_kb':int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),
                    'device':args.device,'peak_cuda_memory_bytes':int(torch.cuda.max_memory_allocated()) if args.device=='cuda' else None})
    if (metrics['frames_processed'],metrics['frames_scored'],metrics['tbptt_chunks'],
        metrics['optimizer_updates'],metrics['temporal_gradient_horizon_frames'])!=(3001,200,1,1,200):
        raise ValueError('Incorrect true BPTT accounting: '+str(metrics))
    if not np.isfinite([metrics['loss'],metrics['grad_norm']]).all():
        raise ValueError('Nonfinite update')
    conf=dict(pconf,ablation='true_2s_temporal_BPTT',
              true_tbptt_seconds=2.,activation_checkpoint_frames=50,activation_checkpoint_prefix_frames=100,
              fork_checkpoint_sha256=hash_file(args.fork),
              fresh_validation='dev-clean, frozen 8 new speakers × 5 SNR; no evaluation data seen by optimizer')
    checkpoint={'step':2,'parent_step':1,'config':conf,'state_dict':model.state_dict(),
                'optimizer':optimizer.state_dict(),'history':list(prior['history'])+[metrics],
                'checkpoint_selection':'UNSELECTED until complete fresh 40-case WRR validation',
                'training_change':'Only: 2s connected BPTT instead of 1s, recompute segments of 20 frames; same 2s tail'}
    args.output.mkdir(parents=True,exist_ok=True)
    target=args.output/'step0002.pt'
    temp=target.with_suffix('.pt.tmp');torch.save(checkpoint,temp);os.replace(temp,target)
    reread=torch.load(target,map_location='cpu',weights_only=False)
    if reread['step']!=2 or reread['history'][-1]['optimizer_updates']!=1:
        raise RuntimeError('Saved checkpoint failed reload check')
    (args.output/'history.jsonl').write_text(json.dumps(metrics)+'\n')
    (args.output/'config.json').write_text(json.dumps(conf,indent=2)+'\n')
    print(json.dumps({'checkpoint':str(target),'metrics':metrics,
                      'sha256':hash_file(target)},indent=2),flush=True)
    return target

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--fork',type=Path,required=True)
    p.add_argument('--initial',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--threads',type=int,default=1)
    p.add_argument('--device',choices=['cpu','cuda','mps'],default='cpu')
    run(p.parse_args())