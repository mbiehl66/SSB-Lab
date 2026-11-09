"""Component tests for data segregation, physical SNR, reproducibility and loss."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare import split_speakers
from mixtures import MixtureDataset, mix_at_snr, rms
from train import speech_preserving_loss


def test_no_speaker_leakage():
    paths = [f'train-clean-subset/{i}/chapter/{i}-1.opus' for i in range(40)]
    train, val = split_speakers(paths)
    assert len(train) == 32 and len(val) == 8
    assert not train.intersection(val)
    assert split_speakers(paths) == (train, val)


@pytest.mark.parametrize('snr_db', [-15, -10, -5, 0, 5])
def test_mixing_snr(snr_db):
    rng = np.random.default_rng(42)
    clean = (np.sin(2 * np.pi * 640 * np.arange(16000) / 8000) * .25).astype('float32')
    noise = rng.standard_normal(len(clean)).astype('float32')
    noisy, _ = mix_at_snr(clean, noise, snr_db)
    added = noisy - clean
    # Uniform sine, all active; measured SNR should equal assigned nominal SNR.
    active = np.abs(clean) > max(.003, .03 * np.max(np.abs(clean)))
    found = 20 * np.log10(rms(clean[active]) / rms(added[active]))
    assert abs(found - snr_db) < .05


def test_empty_speech_rejected():
    with pytest.raises(ValueError, match='active'):
        mix_at_snr(np.zeros(8000, 'float32'), np.ones(8000, 'float32'), 0)


def test_dataset_paired_and_independent(tmp_path):
    for split in ('train', 'val'):
        (tmp_path / 'clean' / split).mkdir(parents=True)
        (tmp_path / 'noise' / split).mkdir(parents=True)
        np.save(tmp_path / 'clean' / split / 's.npy', np.sin(np.arange(16000) / 14).astype('float32') * .2)
        np.save(tmp_path / 'noise' / split / 'n.npy', np.cos(np.arange(16000) / 10).astype('float32'))
    manifest = {"speech": [{"split": s, "path": f'clean/{s}/s.npy'} for s in ('train', 'val')],
                "noise": [{"split": s, "path": f'noise/{s}/n.npy'} for s in ('train', 'val')]}
    path = tmp_path / 'manifest.json'
    path.write_text(json.dumps(manifest))
    train1 = MixtureDataset(path, 'train', 3, .8, 2., 5)
    train2 = MixtureDataset(path, 'train', 3, .8, 2., 5)
    noisy, clean, snr = train1[1]
    noisy2, clean2, snr2 = train2[1]
    assert len(noisy) == len(clean) == 6400
    assert np.array_equal(noisy, noisy2) and np.array_equal(clean, clean2)
    assert snr == snr2
    train1.set_epoch(1)
    assert not np.array_equal(train1[1][0], noisy)


def test_loss_gradients_and_onset():
    t = torch.arange(1600).float().unsqueeze(0)
    clean = (torch.sin(t / 11) * .1 * (t >= 400)).float()
    pred = (clean * .8).detach().requires_grad_(True)
    loss = speech_preserving_loss(pred, clean)
    assert torch.isfinite(loss)
    loss.backward()
    assert pred.grad is not None and torch.isfinite(pred.grad).all()
    assert float(pred.grad.abs().sum()) > 0