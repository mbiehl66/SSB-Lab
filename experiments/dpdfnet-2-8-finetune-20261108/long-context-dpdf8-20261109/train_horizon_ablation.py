#!/usr/bin/env python3
"""Single-variable DPDFNet-8 horizon experiment from a frozen prior checkpoint.

Extends the gradient tail from 2s to 4s without changing the acoustic loss,
30s episode, recurrent state, learning rate, optimizer moment estimates, or
which deterministic mixture is used for the next absolute optimizer step.

No checkpoint selection is performed here: full paired ASR is required.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time
import numpy as np
import torch
from long_mixtures import LongMixtureDataset, SNRS, SNRS_WEIGHTS
from train_long8 import train_one_long_passage, hash_file, DPDFNet8KHz
from suppression_policy import SNR_WEIGHTS


def ablation_config(prior, initial, manifest, gradient_tail):
    original = prior['config']
    required = {'blocks': 8, 'clip_seconds': 30., 'tbptt_seconds': 1.,
                'grad_tail_seconds': 2., 'lr': 3e-6, 'seed': 20261109,
                'source_hash': hash_file(initial),
                'manifest_hash': hash_file(manifest)}
    for key, value in required.items():
        if original.get(key) != value:
            raise ValueError(f'Unexpected parent training setup for {key}: {original.get(key)!r} != {value!r}')
    if prior.get('step') != 1:
        raise ValueError('Experiment must fork from the preserved step-1 checkpoint')
    if gradient_tail != 4.0:
        raise ValueError('This controlled experiment is explicitly the 4-second gradient-tail arm')
    if original.get('snr_sampling_weights') != {str(int(s)):float(w) for s,w in zip(SNRS,SNRS_WEIGHTS)}:
        raise ValueError('Sampling weights changed')
    if original.get('wrr_selection_weights') != {str(k):float(v) for k,v in SNR_WEIGHTS.items()}:
        raise ValueError('WRR selection weights changed')
    return {'arm':'gradient_tail_4_seconds','parent_step':1,'new_absolute_step':2,
            'fork_checkpoint_sha256':None,'baseline_gradient_tail_seconds':2.,
            'gradient_tail_seconds':4.,'loss_version':'legacy_complex_mag_v1_unchanged',
            'learning_rate':original['lr'],'passage_seconds':30.,
            'tbptt_seconds':1.,'seed':original['seed'],
            'source_hash':original['source_hash'], 'manifest_hash':original['manifest_hash'],
            'snr_sampling_weights':original['snr_sampling_weights'],
            'wrr_selection_weights':original['wrr_selection_weights'],
            'selection':'8-speaker, 5-SNR weighted WRR, paired stock-defined trim, full observations also required'}


def perform(args):
    if args.output.resolve()==args.fork.resolve().parent.resolve():
        raise ValueError('Output must not overwrite step-1 run directory')
    if args.output.exists() and any(args.output.iterdir()):
        raise FileExistsError('Refusing to overwrite nonempty output experiment')
    torch.set_num_threads(args.threads)
    torch.manual_seed(20261109)
    prior=torch.load(args.fork,map_location='cpu',weights_only=False)
    config=ablation_config(prior,args.initial,args.manifest,args.gradient_tail_seconds)
    config['fork_checkpoint_sha256']=hash_file(args.fork)
    model=DPDFNet8KHz(dprnn_num_blocks=8)
    model.load_state_dict(prior['state_dict'], strict=True)
    for parameter in model.enc.lsnr_fc.parameters():
        parameter.requires_grad_(False)
    opt=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=config['learning_rate'])
    opt.load_state_dict(prior['optimizer'])
    training=LongMixtureDataset(args.manifest,clip_s=30.,seed=config['seed'])
    noisy,clean,snr,speaker=training[prior['step']]
    start=time.monotonic()
    values=train_one_long_passage(model,opt,noisy,clean,tbptt_frames=100,grad_tail_frames=400)
    values.update({'snr_db':float(snr),'speaker':str(speaker),
                   'elapsed_seconds':round(time.monotonic()-start,2),
                   'absolute_step':2,'parent_absolute_step':1})
    if (values['frames_processed'],values['frames_scored'],values['warmup_frames'],values['optimizer_updates'])!=(3001,400,2601,1):
        raise RuntimeError(f'Unexpected long-context accounting: {values}')
    if not np.isfinite(values['loss']) or not np.isfinite(values['grad_norm']):
        raise ValueError('Nonfinite training quantities')
    ckpt={'config':config,'step':2,'parent_step':1,'state_dict':model.state_dict(),
          'optimizer':opt.state_dict(),'history':list(prior['history'])+[values],
          'checkpoint_selection':'Unselected: must complete 40-case paired WRR validation',
          'ablation':'4-second gradient tail versus baseline 2-second tail, all else fixed'}
    args.output.mkdir(parents=True,exist_ok=True)
    destination=args.output/'step0002.pt'
    tmp=destination.with_suffix('.pt.tmp')
    torch.save(ckpt,tmp)
    os.replace(tmp,destination)
    (args.output/'history.jsonl').write_text(json.dumps(values)+'\n')
    (args.output/'config.json').write_text(json.dumps(config,indent=2)+'\n')
    print(json.dumps({'checkpoint':str(destination),'config':config,'training':values},indent=2),flush=True)
    # Reload and verify saved data and weights before acknowledging success.
    check=torch.load(destination,map_location='cpu',weights_only=False)
    if check['step']!=2 or check['history'][-1]['optimizer_updates']!=1:
        raise RuntimeError('Checkpoint failed reload verification')
    return destination


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--fork',type=Path,required=True)
    p.add_argument('--initial',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--gradient-tail-seconds',type=float,default=4.)
    p.add_argument('--threads',type=int,default=1)
    perform(p.parse_args())