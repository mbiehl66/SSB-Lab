#!/usr/bin/env python3
"""Fine-tune DPDFNet-8 (16 kHz) on SSB-band speech mixtures.

Data: LibriSpeech train-clean-100 FLAC (native 16 kHz) -> 300-3100 Hz bandpass,
mixed with band-limited Gaussian noise at SNRs sampled with the operating weights.
Loss: SI-SDR + multi-resolution spectral convergence. WRR is the acceptance gate
and is measured separately by the SSH harness.

CPU-only: MPS cannot back-propagate this model's unfold op.
"""
import argparse, glob, math, random, sys, time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
import torch.nn.functional as F
from scipy.signal import butter, sosfilt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'vendor/DPDFNet/model'))

FS = 16000
BAND = butter(5, [300, 3100], btype='bandpass', fs=FS, output='sos')
WEIGHTS = {-10: 0.05, -5: 0.35, 0: 0.35, 5: 0.20, 10: 0.05}
SNRS = list(WEIGHTS)
SNR_P = list(WEIGHTS.values())

CORPUS = '/Users/mbiehl/Downloads/LibriSpeech/train-clean/train-clean-100'


def band(x):
    return sosfilt(BAND, x).astype(np.float32)


def load_clip(path, seconds, rng):
    x, sr = sf.read(path, dtype='float32', always_2d=False)
    assert sr == FS, sr
    if x.ndim > 1:
        x = x.mean(axis=1)
    n = int(seconds * FS)
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    start = rng.integers(0, len(x) - n + 1) if len(x) > n else 0
    return band(x[start:start + n])


def mix(clean, snr_db, rng):
    noise = band(rng.standard_normal(len(clean)).astype(np.float32))
    sp = float(np.mean(clean.astype(np.float64) ** 2)) + 1e-12
    npow = float(np.mean(noise.astype(np.float64) ** 2)) + 1e-12
    noise *= math.sqrt(sp / npow) * 10 ** (-snr_db / 20)
    return (clean + noise).astype(np.float32), clean


def batch(paths, seconds, rng):
    xs, ys = [], []
    for p in paths:
        c = load_clip(p, seconds, rng)
        snr = SNRS[rng.choice(len(SNRS), p=SNR_P)]
        m, c = mix(c, snr, rng)
        xs.append(m); ys.append(c)
    return torch.from_numpy(np.stack(xs)), torch.from_numpy(np.stack(ys))


def si_sdr_loss(est, ref, eps=1e-8):
    est = est - est.mean(dim=-1, keepdim=True)
    ref = ref - ref.mean(dim=-1, keepdim=True)
    proj = (est * ref).sum(-1, keepdim=True) * ref / (ref.pow(2).sum(-1, keepdim=True) + eps)
    noise = est - proj
    ratio = (proj.pow(2).sum(-1) + eps) / (noise.pow(2).sum(-1) + eps)
    return -10 * torch.log10(ratio + eps).mean()


def spectral_loss(est, ref):
    loss = 0.0
    for n_fft, hop in ((512, 128), (1024, 256), (256, 64)):
        win = torch.hann_window(n_fft, device=est.device)
        E = torch.stft(est, n_fft, hop, window=win, return_complex=True).abs()
        R = torch.stft(ref, n_fft, hop, window=win, return_complex=True).abs()
        loss = loss + ((E - R).norm(p='fro', dim=(-2, -1)) / (R.norm(p='fro', dim=(-2, -1)) + 1e-8)).mean()
        loss = loss + F.l1_loss(torch.log(E + 1e-8), torch.log(R + 1e-8))
    return loss / 3


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--steps', type=int, default=1000)
    ap.add_argument('--batch', type=int, default=8)
    ap.add_argument('--seconds', type=float, default=2.0)
    ap.add_argument('--lr', type=float, default=3e-5)
    ap.add_argument('--threads', type=int, default=8)
    ap.add_argument('--ckpt', default='/Users/mbiehl/.cache/dpdfnet-train/dpdfnet8.pth')
    ap.add_argument('--out', default=str(HERE / 'checkpoints'))
    ap.add_argument('--log-every', type=int, default=10)
    ap.add_argument('--save-every', type=int, default=250)
    ap.add_argument('--init', default=None, help='start from this checkpoint instead of the pretrained one')
    ap.add_argument('--step-offset', type=int, default=0)
    ap.add_argument('--smoke', action='store_true')
    a = ap.parse_args()

    torch.set_num_threads(a.threads)
    rng = np.random.default_rng(0)
    random.seed(0)

    paths = sorted(glob.glob(f'{CORPUS}/*/*/*.flac'))
    random.shuffle(paths)
    print(f'corpus {len(paths)} files', flush=True)

    from dpdfnet import DPDFNet
    ckpt = a.init or a.ckpt
    if not Path(ckpt).exists():
        from huggingface_hub import hf_hub_download
        ckpt = hf_hub_download('Ceva-IP/DPDFNet', 'checkpoints/dpdfnet8.pth',
                               cache_dir='/Users/mbiehl/.cache/dpdfnet-train')
    print('checkpoint', ckpt, flush=True)
    model = DPDFNet(dprnn_num_blocks=8)
    model.load_state_dict(torch.load(ckpt, map_location='cpu', weights_only=True), strict=True)
    model.train()
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(a.steps, 1))

    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    t_start = time.time()
    for step in range(1, a.steps + 1):
        idx = rng.choice(len(paths), a.batch, replace=False)
        x, y = batch([paths[i] for i in idx], a.seconds, rng)
        est, _ = model(x)
        n = min(est.shape[-1], y.shape[-1])
        est, y = est[..., :n], y[..., :n]
        loss = 0.5 * si_sdr_loss(est, y) + 0.5 * spectral_loss(est, y)
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step(); sched.step()
        if step % a.log_every == 0 or step == 1:
            el = time.time() - t_start
            print(f'step {step:5d}/{a.steps}  loss {loss.item():7.3f}  '
                  f'{(step * a.batch * a.seconds) / el:5.2f} audio-s/wall-s  '
                  f'eta {(a.steps - step) * el / step / 60:5.1f} min', flush=True)
        if step % a.save_every == 0 or step == a.steps:
            p = out / f'dpdfnet8_ssb_step{step + a.step_offset}.pth'
            torch.save(model.state_dict(), p)
            print('saved', p, flush=True)
        if a.smoke and step >= 3:
            break

    print('done in %.1f min' % ((time.time() - t_start) / 60), flush=True)


if __name__ == '__main__':
    main()
