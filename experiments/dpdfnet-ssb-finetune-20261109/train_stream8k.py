#!/usr/bin/env python3
"""BPTT fine-tune of the released 8 kHz DPDFNet-8 streaming graph on SSB mixtures.

The released checkpoint only matches the streaming architecture, so we train it
in that form: per-frame spectra with the RNN state threaded across frames, loss
on the enhanced spectra, first 0.5 s masked out (cold-start warm-up).

CPU only; state is 1-D so examples are processed sequentially.
"""
import argparse, glob, math, random, sys, time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
import torch.nn.functional as F
from scipy.signal import butter, sosfilt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'vendor/DPDFNet'))

FS_8K, FS_SRC = 8000, 16000
WIN, HOP = 160, 80
BAND = butter(5, [300, 3100], btype='bandpass', fs=FS_8K, output='sos')
BAND16 = butter(5, [300, 3100], btype='bandpass', fs=FS_SRC, output='sos')
W = math.pi
VORBIS = np.sin((W / 2) * np.sin(np.pi * (np.arange(WIN) + 0.5) / WIN) ** 2).astype(np.float32)
WEIGHTS = {-10: 0.05, -5: 0.35, 0: 0.35, 5: 0.20, 10: 0.05}
SNRS = list(WEIGHTS); SNR_P = list(WEIGHTS.values())
CORPUS = '/Users/mbiehl/Downloads/LibriSpeech/train-clean/train-clean-100'


def load_pair(path, seconds, rng):
    x, sr = sf.read(path, dtype='float32', always_2d=False)
    if x.ndim > 1: x = x.mean(axis=1)
    from scipy.signal import resample_poly
    if sr != FS_8K: x = resample_poly(x, 1, sr // FS_8K).astype(np.float32)
    clean = sosfilt(BAND, x).astype(np.float32)
    n = int(seconds * FS_8K)
    if len(clean) < n: clean = np.pad(clean, (0, n - len(clean)))
    s = rng.integers(0, len(clean) - n + 1) if len(clean) > n else 0
    clean = clean[s:s + n]
    noise = sosfilt(BAND, rng.standard_normal(n).astype(np.float32)).astype(np.float32)
    noise *= math.sqrt(np.mean(clean ** 2) / (np.mean(noise ** 2) + 1e-12)) * 10 ** (-SNRS[rng.choice(len(SNRS), p=SNR_P)] / 20)
    return (clean + noise).astype(np.float32), clean


def frames(sig):
    n = 1 + (len(sig) - WIN) // HOP
    idx = np.arange(WIN)[None, :] + HOP * np.arange(n)[:, None]
    return sig[idx] * VORBIS  # (T, WIN)


def to_spec(fr):
    sp = np.fft.rfft(fr, n=WIN, axis=1)                    # (T, 81)
    return np.stack([sp.real, sp.imag], axis=-1).astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--steps', type=int, default=1000)
    ap.add_argument('--examples', type=int, default=2, help='examples per step (sequential)')
    ap.add_argument('--seconds', type=float, default=2.0)
    ap.add_argument('--warmup', type=float, default=0.5, help='seconds masked from loss')
    ap.add_argument('--lr', type=float, default=5e-5)
    ap.add_argument('--threads', type=int, default=8)
    ap.add_argument('--out', default=str(HERE / 'checkpoints'))
    ap.add_argument('--save-every', type=int, default=100)
    ap.add_argument('--log-every', type=int, default=10)
    ap.add_argument('--smoke', action='store_true')
    ap.add_argument('--phase-weight', type=float, default=1.0,
                    help='weight on 1-cos(phase error); 0 disables the phase term')
    ap.add_argument('--phase-floor', type=float, default=1e-3,
                    help='reference-magnitude floor below which phase loss is masked')
    ap.add_argument('--loss-mode', choices=['logl1', 'linear'], default='logl1',
                    help='logl1 = original log-magnitude L1 (has shrinkage bias); '
                         'linear = normalized linear L1 + complex MSE + gated level')
    ap.add_argument('--freeze-bn', action='store_true',
                    help='freeze BatchNorm running stats at the base checkpoint values')
    a = ap.parse_args()

    torch.set_num_threads(a.threads)
    rng = np.random.default_rng(0); random.seed(0)
    paths = sorted(glob.glob(f'{CORPUS}/*/*/*.flac')); random.shuffle(paths)
    print(f'corpus {len(paths)} files', flush=True)

    from onnx_model.dpdfnet_8khz import DPDFNet8KHz, correct_state_dict
    from huggingface_hub import hf_hub_download
    ck = hf_hub_download('Ceva-IP/DPDFNet', 'checkpoints/dpdfnet8_8khz.pth',
                         cache_dir='/Users/mbiehl/.cache/dpdfnet-train')
    model = DPDFNet8KHz(dprnn_num_blocks=8)
    model.load_state_dict(correct_state_dict(torch.load(ck, map_location='cpu', weights_only=True)), strict=True)
    model.train()
    if a.freeze_bn:
        n_bn = 0
        for m in model.modules():
            if isinstance(m, torch.nn.modules.batchnorm._BatchNorm):
                m.eval(); n_bn += 1
        print(f'BN running stats frozen ({n_bn} modules)', flush=True)
    wnorm = float(model.wnorm)
    print('loaded streaming 8 kHz weights; wnorm = %.6f' % wnorm, flush=True)

    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(a.steps, 1))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    skip = int(a.warmup * FS_8K // HOP)
    t0 = time.time()

    for step in range(1, a.steps + 1):
        idx = rng.choice(len(paths), a.examples, replace=False)
        loss = 0.0
        for i in idx:
            mix, clean = load_pair(paths[i], a.seconds, rng)
            smix, sclean = to_spec(frames(mix)), to_spec(frames(clean))
            T = smix.shape[0]
            xin = torch.from_numpy(smix).unsqueeze(1) * wnorm      # (T,1,81,2)
            ref = torch.from_numpy(sclean).unsqueeze(1)
            state = model.initial_state(dtype=torch.float32)
            outs = []
            for t in range(T):
                y, state = model(xin[t:t + 1], state)
                outs.append(y[0, 0])
            est = torch.stack(outs) * (1.0 / wnorm)        # (T,81,2)
            e_r, e_i = est[skip:, :, 0], est[skip:, :, 1]
            r_r, r_i = ref[skip:, 0, :, 0], ref[skip:, 0, :, 1]
            e_mag = torch.sqrt(e_r ** 2 + e_i ** 2 + 1e-8)
            r_mag = torch.sqrt(r_r ** 2 + r_i ** 2 + 1e-8)
            if a.loss_mode == 'logl1':
                spec_loss = F.l1_loss(torch.log(e_mag), torch.log(r_mag))
            else:
                # Linear magnitude L1 + complex MSE + gated level ratio.
                # None of these is reduced by attenuating the output.
                ref_c = ref[skip:, 0]
                spec_loss = F.l1_loss(e_mag, r_mag) / (r_mag.mean() + 1e-8)
                cplx = F.mse_loss(est[skip:], ref_c) / (ref_c.pow(2).mean() + 1e-8)
                ef = e_mag.sum(1); rf = r_mag.sum(1)
                act = (rf > rf.median()).float()
                lvl = torch.log(((ef * act).sum() /
                                 ((rf * act).sum() + 1e-8)).clamp_min(1e-6)).pow(2)
                spec_loss = spec_loss + cplx + 0.1 * lvl
            conv = (e_mag - r_mag).norm() / (r_mag.norm() + 1e-8)
            # Phase term: 1 - cos(phi_est - phi_ref) is a smooth bounded
            # circular distance whose gradient is sin(phi_est - phi_ref).
            # Mask to bins where the clean spectrum has real energy, so the
            # gradient stays well-defined instead of chasing noise phase.
            mask = (r_mag > a.phase_floor).float()
            if a.phase_weight > 0 and mask.sum() > 0:
                dphi = torch.atan2(e_i, e_r) - torch.atan2(r_i, r_r)
                phase_loss = ((1.0 - torch.cos(dphi)) * mask).sum() / mask.sum()
            else:
                phase_loss = torch.zeros((), dtype=est.dtype)
            loss = loss + spec_loss + conv + a.phase_weight * phase_loss
        loss = loss / a.examples
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step(); sched.step()
        if step % a.log_every == 0 or step == 1:
            el = time.time() - t0
            print(f'step {step:5d}/{a.steps}  loss {loss.item():7.4f}  '
                  f'{step * a.examples * a.seconds / el:5.3f} audio-s/wall-s  '
                  f'eta {(a.steps - step) * el / step / 3600:5.2f} h',
                  flush=True)
        if step % a.save_every == 0 or step == a.steps:
            p = out / f'dpdfnet8_8khz_ssb_step{step}.pth'
            torch.save(model.state_dict(), p)
            print('saved', p, flush=True)
        if a.smoke and step >= 2:
            break
    print('done in %.1f min' % ((time.time() - t0) / 60), flush=True)


if __name__ == '__main__':
    main()
