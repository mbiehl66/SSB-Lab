#!/usr/bin/env python3
"""Verify the training front-end (Vorbis STFT / state threading / OLA) reproduces
the deployed streaming pipeline on the same audio."""
import sys, numpy as np, torch
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'vendor/DPDFNet'))
sys.path.insert(0, str(HERE.parent / 'ssb-speaker-disjoint'))

import run_eval as R
from train_stream8k import frames, to_spec, VORBIS, WIN, HOP
from onnx_model.dpdfnet_8khz import DPDFNet8KHz, correct_state_dict
from huggingface_hub import hf_hub_download

clip = 'test_4077_13751_0000'
x = R.load_clip_from_zip(clip)[:8000 * 10]

# deployed path (ONNX StreamEnhancer, what the app uses)
y_ref = R.apply_engine('dpdfnet8', x)

# training front-end path (PyTorch streaming graph, frame by frame, OLA)
ck = hf_hub_download('Ceva-IP/DPDFNet', 'checkpoints/dpdfnet8_8khz.pth',
                     cache_dir='/Users/mbiehl/.cache/dpdfnet-train')
m = DPDFNet8KHz(dprnn_num_blocks=8)
m.load_state_dict(correct_state_dict(torch.load(ck, map_location='cpu', weights_only=True)), strict=True)
m.eval()
sp = to_spec(frames(x.astype(np.float32))) * float(m.wnorm)
state = m.initial_state(dtype=torch.float32)
out = []
with torch.no_grad():
    for t in range(sp.shape[0]):
        y, state = m(torch.from_numpy(sp[t:t + 1]).unsqueeze(1), state)
        z = y[0, 0].numpy() * (1.0 / float(m.wnorm))
        out.append(np.fft.irfft(z[:, 0] + 1j * z[:, 1], n=WIN) * VORBIS)
T = len(out)
sig = np.zeros((T - 1) * HOP + WIN, dtype=np.float32)
for i, fr in enumerate(out):
    sig[i * HOP:i * HOP + WIN] += fr
n = min(len(sig), len(y_ref))
a, b = sig[:n], y_ref[:n].astype(np.float32)
from scipy.signal import correlate
n2 = min(len(a), len(b))
c = correlate(b[:n2], a[:n2], mode='full', method='fft')
lag = int(np.argmax(np.abs(c)) - (n2 - 1))
if lag >= 0:
    aa, bb = a[:n2 - lag], b[lag:n2]
else:
    aa, bb = a[-lag:n2], b[:n2 + lag]
corr = float(np.corrcoef(aa, bb)[0, 1])
gain = float(np.sqrt(np.mean(bb ** 2)) / (np.sqrt(np.mean(aa ** 2)) + 1e-12))
print(f'  best lag {lag} samples ({lag/8:.1f} ms); aligned correlation {corr:.5f}; gain {gain:.4f}')
print(f'clip {clip}: len {n}')
print(f'  rms training-path {np.sqrt(np.mean(a**2)):.5f}   deployed {np.sqrt(np.mean(b**2)):.5f}')
print(f'  correlation {corr:.5f}   gain ratio {gain:.4f}')
