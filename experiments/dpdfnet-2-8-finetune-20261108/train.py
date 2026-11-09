#!/usr/bin/env python3
"""Fine-tune the actual CEVA DPDFNet 8-kHz PyTorch architecture (2 or 8 DPRNN blocks).

Requires the official repository, *PyTorch* .pth checkpoint and prepared dataset.
Never interpret an ONNX-only input as trainable. Preserves optimizer state on resume.
"""
import argparse
import hashlib
import json
import os
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torch.utils.data import DataLoader
from mixtures import MixtureDataset
from validate_wrr import score_model_wrr, better_candidate


def initialize_official_model(official_repo, blocks, checkpoint):
    sys.path.insert(0, str((official_repo / 'model').resolve()))
    from dpdfnet_8khz import DPDFNet8KHz
    model = DPDFNet8KHz(dprnn_num_blocks=blocks)
    ckpt = torch.load(checkpoint, map_location='cpu', weights_only=True)
    weights = ckpt.get('state_dict', ckpt) if isinstance(ckpt, dict) else ckpt
    # Source-checkpoint compatibility is required; never silently skip weights.
    model.load_state_dict(weights, strict=True)
    return model


def spectrogram_loss(pred, ref):
    loss = pred.new_zeros(())
    for nfft, hop in ((160, 80), (320, 160)):
        window = torch.hann_window(nfft, device=pred.device)
        estimate = torch.stft(pred, nfft, hop_length=hop, window=window, return_complex=True).abs()
        desired = torch.stft(ref, nfft, hop_length=hop, window=window, return_complex=True).abs()
        # Penalize missed consonant-band harmonics as well as background energy.
        freq = torch.fft.rfftfreq(nfft, d=1 / 8000).to(pred.device)
        weighting = torch.where((freq >= 600) & (freq <= 3100), 1.4, 1.0)[None, :, None]
        loss = loss + ((estimate - desired).abs() * weighting).mean()
        loss = loss + .15 * ((torch.log(estimate + .01) - torch.log(desired + .01)).abs() * weighting).mean()
    return loss / 2


def speech_preserving_loss(pred, ref):
    if pred.shape != ref.shape:
        raise ValueError(f'Model length changed {tuple(pred.shape)} vs {tuple(ref.shape)}')
    if not torch.isfinite(pred).all():
        raise ValueError('Nonfinite model output')
    # Frame-level positive speech-energy transitions, expanded by 60 ms.
    # This is a soft target weighting, not a forced output speech gate.
    energy = F.avg_pool1d(ref.square().unsqueeze(1), 80, stride=80).sqrt().squeeze(1)
    prev = F.pad(energy[:, :-1], (1, 0))
    threshold = torch.maximum(energy.mean(dim=1, keepdim=True) * .5, energy.new_tensor(.008))
    transitions = ((energy > threshold) & (prev <= threshold)).float().unsqueeze(1)
    onset = F.max_pool1d(F.pad(transitions, (5, 0)), 6, stride=1).squeeze(1)
    weights = (1 + 2 * onset).repeat_interleave(80, dim=1)[:, :ref.shape[1]]
    if weights.shape != ref.shape:
        weights = F.pad(weights, (0, ref.shape[1] - weights.shape[1]), value=1.)
    waveform = ((pred - ref).abs() * weights).mean()
    return waveform + .2 * spectrogram_loss(pred, ref)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def train(args):
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed); np.random.seed(args.seed); random.seed(args.seed)
    device = torch.device(args.device)
    trainset = MixtureDataset(args.manifest, 'train', args.train_passages,
                              args.chunk_seconds, args.passage_seconds, args.seed)
    valset = MixtureDataset(args.manifest, 'val', args.val_passages,
                            args.chunk_seconds, args.passage_seconds, args.seed + 800000)
    model = initialize_official_model(args.official_repo, args.blocks, args.pretrained).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    out = args.output / f'dpdfnet{args.blocks}_8khz'
    out.mkdir(parents=True, exist_ok=True)
    manifest_hash = sha256(args.manifest)
    parent_hash = sha256(args.pretrained)
    # WRR on speaker-disjoint validation is the checkpoint-selection goal.
    # Training loss remains differentiable; WRR itself is a non-differentiable
    # ASR metric and cannot be passed directly to backpropagation.
    select_wrr = args.wrr_manifest is not None
    whisper = None
    if select_wrr:
        from faster_whisper import WhisperModel
        whisper = WhisperModel(args.asr_model, device='cpu', compute_type='int8', cpu_threads=args.threads)
    completed = 0
    best = float('inf')
    best_wrr_record = None
    stock_baseline_record = None
    wr_manifest_hash = sha256(args.wrr_manifest) if select_wrr else None
    if args.resume:
        prior = torch.load(args.resume, map_location='cpu', weights_only=False)
        expected = (args.blocks, manifest_hash, parent_hash, args.chunk_seconds)
        observed = (prior['blocks'], prior['manifest_sha256'], prior['pretrained_sha256'], prior['chunk_seconds'])
        if bool(prior.get('wrr_selection', False)) != select_wrr or prior.get('wrr_manifest_sha256') != wr_manifest_hash:
            raise ValueError('WRR selection mode or manifest changed during resume')
        if expected != observed:
            raise ValueError('Incompatible training resume checkpoint')
        model.load_state_dict(prior['state_dict'], strict=True)
        optimizer.load_state_dict(prior['optimizer'])
        completed = int(prior['epoch'])
        best = float(prior['best_loss'])
        best_wrr_record = prior.get('best_wrr_record')
        stock_baseline_record = prior.get('stock_baseline_record')
        if select_wrr and stock_baseline_record is None:
            raise ValueError('WRR resume checkpoint is missing pretrained-stock WRR baseline')
    if select_wrr and stock_baseline_record is None:
        # Train/validation speakers are disjoint; no test-clean data is used.
        stock = score_model_wrr(model, device, args.wrr_manifest, whisper)
        stock_baseline_record = {'weighted_wrr_pct': stock['weighted_wrr_pct'],
                                 'weighted_wer_pct': stock['weighted_wer_pct']}
        (out / 'pretrained_validation_wrr.json').write_text(json.dumps(stock, indent=2))
        print('PRETRAINED_STOCK_WRR', json.dumps(stock_baseline_record),flush=True)
    start = time.monotonic()
    for epoch in range(completed + 1, args.epochs + 1):
        trainset.set_epoch(epoch)
        gen = torch.Generator().manual_seed(args.seed + epoch)
        tl = DataLoader(trainset, batch_size=args.batch, shuffle=True, generator=gen, num_workers=0)
        vl = DataLoader(valset, batch_size=args.batch, shuffle=False, num_workers=0)
        model.train()
        t_losses = []
        for noisy, clean, _snr in tl:
            noisy, clean = noisy.to(device), clean.to(device)
            optimizer.zero_grad(set_to_none=True)
            enhanced, _lsnr = model(noisy)
            loss = speech_preserving_loss(enhanced, clean)
            if not torch.isfinite(loss):
                raise ValueError('Nonfinite training loss')
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5)
            optimizer.step()
            t_losses.append(float(loss.detach()))
        # Holdout loss uses deployed inference behavior (including the model's
        # eval-mode ISTFT); do not leave train-mode normalization active.
        model.eval()
        v_losses = []
        with torch.no_grad():
            for noisy, clean, _snr in vl:
                pred, _ = model(noisy.to(device))
                v_losses.append(float(speech_preserving_loss(pred, clean.to(device))))
        val_loss = float(np.mean(v_losses))
        if not np.isfinite(val_loss):
            raise ValueError('Nonfinite validation loss')
        record = {'epoch': epoch, 'train_loss': float(np.mean(t_losses)), 'val_loss': val_loss,
                  'blocks': args.blocks, 'elapsed_seconds': round(time.monotonic()-start, 1)}
        print(json.dumps(record), flush=True)
        is_best_loss = val_loss < best
        best = min(best, val_loss)
        # Score every epoch on the fixed 8-speaker validation corpus. All
        # SNR-specific ceilings were frozen before this fit, not tuned per test.
        wrr = score_model_wrr(model, device, args.wrr_manifest, whisper) if select_wrr else None
        is_best_wrr = better_candidate(wrr, best_wrr_record) if select_wrr else False
        if is_best_wrr:
            best_wrr_record = {'weighted_wrr_pct': wrr['weighted_wrr_pct'],
                               'weighted_wer_pct': wrr['weighted_wer_pct'], 'epoch': epoch}
        if wrr is not None:
            record['val_weighted_WRR_pct'] = wrr['weighted_wrr_pct']
            record['val_WRR_delta_vs_stock_pp'] = wrr['weighted_wrr_pct'] - stock_baseline_record['weighted_wrr_pct']
            record['val_weighted_WER_pct'] = wrr['weighted_wer_pct']
            record['val_WER_delta_vs_stock_pp'] = wrr['weighted_wer_pct'] - stock_baseline_record['weighted_wer_pct']
            record['val_WRR_by_SNR_pct'] = {s: x['WRR_pct'] for s,x in wrr['by_snr'].items()}
            record['val_WER_by_SNR_pct'] = {s: x['WER_pct'] for s,x in wrr['by_snr'].items()}
            with (out / 'validation_wrr.jsonl').open('a') as handle:
                handle.write(json.dumps({'epoch':epoch, **wrr})+'\n')
        print('SELECTION', json.dumps({'epoch':epoch, 'best_wrr':is_best_wrr,
                        'best_loss':is_best_loss, **({} if wrr is None else {
                        'weighted_WRR':wrr['weighted_wrr_pct'], 'weighted_WER':wrr['weighted_wer_pct']})}), flush=True)
        state = {'state_dict': model.state_dict(), 'optimizer': optimizer.state_dict(),
                 'epoch': epoch, 'best_loss': best, 'blocks': args.blocks,
                 'pretrained_sha256': parent_hash, 'manifest_sha256': manifest_hash,
                 'chunk_seconds': args.chunk_seconds, 'seed': args.seed,
                 'wrr_selection': select_wrr, 'wrr_manifest_sha256': wr_manifest_hash,
                 'best_wrr_record': best_wrr_record, 'stock_baseline_record': stock_baseline_record,
                 'training_config': {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()}}
        torch.save(state, out / 'last.pt')
        if is_best_loss:
            torch.save(state, out / 'best_loss.pt')
        if select_wrr and is_best_wrr:
            torch.save(state, out / 'best_wrr.pt')
        if not select_wrr and is_best_loss:
            torch.save(state, out / 'best.pt')
        if select_wrr and is_best_wrr:
            torch.save(state, out / 'best.pt')  # WRR-selected convenience name
        with (out / 'history.jsonl').open('a') as f:
            f.write(json.dumps(record) + '\n')
    return out


def cli():
    p = argparse.ArgumentParser()
    p.add_argument('--blocks', required=True, type=int, choices=(2, 8))
    p.add_argument('--official-repo', type=Path, required=True)
    p.add_argument('--pretrained', type=Path, required=True)
    p.add_argument('--manifest', type=Path, default=Path('data/manifest.json'))
    p.add_argument('--output', type=Path, default=Path('results'))
    p.add_argument('--device', default='cpu', choices=('cpu', 'cuda', 'mps'))
    p.add_argument('--threads', type=int, default=4)
    p.add_argument('--epochs', type=int, default=10)
    p.add_argument('--train-passages', type=int, default=800)
    p.add_argument('--val-passages', type=int, default=96)
    p.add_argument('--passage-seconds', type=float, default=20.03)
    p.add_argument('--chunk-seconds', type=float, default=2.)
    p.add_argument('--batch', type=int, default=2)
    p.add_argument('--lr', type=float, default=3e-4)
    p.add_argument('--seed', type=int, default=20261108)
    p.add_argument('--wrr-manifest', type=Path, help='Fixed training-validation WAV/ground-truth manifest; best.pt chosen by WRR')
    p.add_argument('--asr-model', default='base.en', help='Offline model path or name (faster-whisper base.en)')
    p.add_argument('--resume', type=Path)
    return p.parse_args()


if __name__ == '__main__':
    train(cli())