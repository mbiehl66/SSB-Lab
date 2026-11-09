"""Deterministic, paired speech/noise data for DPDFNet-2 and -8 training."""
import json
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt
from torch.utils.data import Dataset

SR = 8000


def rms(x):
    return float(np.sqrt(np.mean(np.square(x, dtype=np.float64)) + 1e-12))


def mix_at_snr(clean, noise, snr_db):
    """Speech-to-noise energy ratio on non-silent active speech samples."""
    clean = np.asarray(clean, dtype=np.float32)
    noise = np.asarray(noise, dtype=np.float32)
    if clean.shape != noise.shape:
        raise ValueError('Mismatched array shapes')
    if not np.isfinite(clean).all() or not np.isfinite(noise).all():
        raise ValueError('Non-finite samples')
    active = np.abs(clean) > max(.003, .03 * float(np.max(np.abs(clean))))
    if int(active.sum()) < SR // 10:
        raise ValueError('Insufficient active clean speech')
    speech_rms = rms(clean[active]); noise_rms = rms(noise[active])
    scale = speech_rms / (noise_rms * 10.0 ** (float(snr_db) / 20))
    return (clean + scale * noise).astype('float32'), float(scale)


def make_passage(clean_paths, duration, rng, gap_range=(.3, .9)):
    samples = int(duration * SR)
    seq = []
    accumulated = 0
    # Prefix silence preserves the 4-second radio-noise pre-roll used in evaluation;
    # training chooses onset with short, varied inter-utterance gaps instead.
    while accumulated < samples:
        gap = np.zeros(round(float(rng.uniform(*gap_range)) * SR), dtype='float32')
        seq.append(gap); accumulated += len(gap)
        path = clean_paths[int(rng.integers(len(clean_paths)))]
        audio = np.load(path, mmap_mode='r')
        if len(audio) > samples:
            start = int(rng.integers(len(audio) - samples + 1))
            audio = audio[start:start + samples]
        seq.append(np.asarray(audio, dtype='float32'))
        accumulated += len(audio)
    return np.concatenate(seq)[:samples].astype('float32')


def make_noise(records, root, duration, rng):
    size = int(duration * SR)
    pick = int(rng.integers(4))
    if pick < 2 and records:
        item = records[int(rng.integers(len(records)))]
        source = np.load(root / item['path'], mmap_mode='r')
        # Keep continuous recording structure while wrapping short sources.
        offset = int(rng.integers(len(source)))
        if len(source) >= size + offset:
            noise = np.asarray(source[offset:offset + size], dtype='float32').copy()
        else:
            noise = np.tile(np.asarray(source), int(np.ceil((size + offset) / len(source))))[offset:offset + size]
    else:
        noise = rng.standard_normal(size).astype('float32')
        if pick == 3:
            noise = sosfilt(butter(3, 1600, btype='low', fs=SR, output='sos'), noise).astype('float32')
        noise = sosfilt(butter(5, (280, 3100), btype='bandpass', fs=SR, output='sos'), noise).astype('float32')
    if rms(noise) < 1e-6:
        raise ValueError('Silent noise sample')
    # Normalization only; the final SNR is assigned independently.
    return (noise / rms(noise)).astype('float32')


class MixtureDataset(Dataset):
    def __init__(self, manifest, split, n, chunk_seconds=2., passage_seconds=20.03, seed=20261108):
        self.root = Path(manifest).parent
        self.manifest = json.loads(Path(manifest).read_text())
        if split not in ('train', 'val'):
            raise ValueError(split)
        self.clean_paths = [self.root / r['path'] for r in self.manifest['speech'] if r['split'] == split]
        self.noise = [r for r in self.manifest['noise'] if r['split'] == split]
        if not self.clean_paths or not self.noise:
            raise ValueError(f'No speech/noise files available for {split}')
        self.n = n
        self.split = split
        self.seed = seed
        self.chunk_seconds = float(chunk_seconds)
        self.passage_seconds = float(passage_seconds)
        if self.chunk_seconds > self.passage_seconds or self.chunk_seconds < .1:
            raise ValueError('chunk_seconds must be in [0.1, passage_seconds]')
        self.epoch = 0

    def __len__(self):
        return self.n

    def set_epoch(self, epoch):
        self.epoch = int(epoch)

    def __getitem__(self, i):
        # Exactly matched examples for both architectures, given epoch+seed.
        # Validation epoch=0 fixed across training and across architectures.
        rng = np.random.default_rng(self.seed + 1000003 * self.epoch + int(i))
        clean = make_passage(self.clean_paths, self.passage_seconds, rng)
        noise = make_noise(self.noise, self.root, self.passage_seconds, rng)
        snr = float(rng.uniform(-15., 6.))
        mixed, scale = mix_at_snr(clean, noise, snr)
        width = int(round(self.chunk_seconds * SR))
        start = 0 if width == len(mixed) else int(rng.integers(0, len(mixed) - width + 1))
        return mixed[start:start + width].copy(), clean[start:start + width].copy(), np.float32(snr)