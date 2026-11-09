#!/usr/bin/env python3
"""Controlled phase-reduced perceptual magnitude loss arm, 2s tail from step1.

Same seed, exact audio, 30s continuous context, 1s TBPTT chunks, final 2s
scored, AdamW optimizer state, and 3e-6 LR as original rejected step2.
Only change: scalar differentiable loss. No direct ASR gradient is claimed.
"""
import argparse,json,os,time
from pathlib import Path
import numpy as np
import torch
from long_mixtures import LongMixtureDataset
from train_long8 import train_one_long_passage, DPDFNet8KHz, hash_file
from train_horizon_ablation import ablation_config


def speech_magnitude_loss(pred,ref,previous_strength=None):
    """Phase-reduced magnitude/logmag loss weighted toward speech and consonants.

    At low SNR this prioritizes preservation of the target spectral envelope,
    not perfect complex STFT phase. This is a *hypothesis*, not WRR itself.
    """
    if pred.shape != ref.shape or pred.ndim!=4 or pred.shape[-2:]!=(81,2):
        raise ValueError('Unexpected complex spectral input shape')
    # Smooth epsilon prevents unstable sqrt/log near silence. Target is detached.
    ref=ref.detach()
    pmag=torch.sqrt(pred.square().sum(-1)+1e-6)
    rmag=torch.sqrt(ref.square().sum(-1)+1e-6)
    strength=rmag.mean(-1).squeeze(0)
    limit=strength.max().clamp_min(1e-6)
    # Speech-active frames matter; retain lower noise-only weight for suppression.
    speech_w=torch.where(strength>.06*limit,3.0,0.3)
    previous=torch.cat((strength.new_zeros(1) if previous_strength is None else previous_strength.view(1),strength[:-1]))
    speech_w=speech_w+2.0*((strength>.12*limit)&(previous<=.12*limit)).float()
    f=torch.arange(81,device=pred.device)*50.
    consonant_w=1.0+0.6*((f>=600)&(f<=3100)).float()
    w=speech_w[None,:,None]*consonant_w[None,None,:]
    # Pred/reference already normalized by the same official wnorm.
    mag_diff=(pmag-rmag).abs()
    rel_log=(torch.log1p(pmag/.05)-torch.log1p(rmag/.05)).abs()
    phase_term=(pred-ref).abs().mean(-1)
    return ((mag_diff+0.0125*rel_log+0.10*phase_term)*w).mean()


def loss_arm_config(prior,initial,manifest):
    # The horizon baseline always validates historical provenance and sampling.
    base=ablation_config(prior,initial,manifest,4.)
    base.update(arm='loss_speech_magnitude_v1',gradient_tail_seconds=2.,
                baseline_gradient_tail_seconds=2.,new_absolute_step=2,
                loss_version='speech_magnitude_log_phase10_v1',
                loss_hypothesis='Emphasize magnitude and target speech, reduce phase mismatch pressure; WRR still selects checkpoint')
    return base


def perform(args):
    if args.output.resolve()==args.fork.parent.resolve():raise ValueError('Output cannot replace original run')
    if args.output.exists() and any(args.output.iterdir()):raise FileExistsError('Output already populated')
    torch.set_num_threads(args.threads)
    torch.manual_seed(20261109)
    prior=torch.load(args.fork,map_location='cpu',weights_only=False)
    conf=loss_arm_config(prior,args.initial,args.manifest)
    conf['fork_checkpoint_sha256']=hash_file(args.fork)
    model=DPDFNet8KHz(dprnn_num_blocks=8)
    model.load_state_dict(prior['state_dict'],strict=True)
    for param in model.enc.lsnr_fc.parameters():param.requires_grad_(False)
    opt=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=conf['learning_rate'])
    opt.load_state_dict(prior['optimizer'])
    ds=LongMixtureDataset(args.manifest,clip_s=30.,seed=conf['seed'])
    noisy,clean,snr,speaker=ds[1]
    t=time.monotonic()
    row=train_one_long_passage(model,opt,noisy,clean,100,grad_tail_frames=200,loss_function=speech_magnitude_loss)
    row.update(snr_db=float(snr),speaker=str(speaker),absolute_step=2,parent_absolute_step=1,
               elapsed_seconds=round(time.monotonic()-t,2))
    if (row['frames_processed'],row['frames_scored'],row['warmup_frames'],row['optimizer_updates'])!=(3001,200,2801,1):
        raise AssertionError(f'Unexpected frame accounting {row}')
    if not np.isfinite(row['loss']) or not np.isfinite(row['grad_norm']):raise ValueError('Nonfinite loss or gradient')
    out={'config':conf,'step':2,'parent_step':1,'state_dict':model.state_dict(),'optimizer':opt.state_dict(),
         'history':list(prior['history'])+[row],
         'checkpoint_selection':'Unselected until full paired WRR evaluation',
         'ablation':'Only acoustic loss differs from original step2'}
    args.output.mkdir(parents=True,exist_ok=True)
    p=args.output/'step0002.pt'
    tmp=p.with_suffix('.pt.tmp');torch.save(out,tmp);os.replace(tmp,p)
    (args.output/'history.jsonl').write_text(json.dumps(row)+'\n')
    (args.output/'config.json').write_text(json.dumps(conf,indent=2)+'\n')
    chk=torch.load(p,map_location='cpu',weights_only=False)
    if chk['step']!=2 or chk['config']['loss_version']!=conf['loss_version']:raise RuntimeError('Checkpoint reload failed')
    print(json.dumps({'checkpoint':str(p),'config':conf,'training':row},indent=2),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--fork',type=Path,required=True)
    p.add_argument('--initial',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--threads',type=int,default=1)
    perform(p.parse_args())