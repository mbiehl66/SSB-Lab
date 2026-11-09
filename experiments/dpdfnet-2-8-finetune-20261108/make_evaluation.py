#!/usr/bin/env python3
"""Create speaker-disjoint, matched test-clean speech+Gaussian receiver-noise WAVs.

This is an *independent acoustic test* set, not annotated live HF traffic.
Speaker IDs and text references are recorded for paired WER/WRR scoring.
"""
import argparse
import io
import json
import tarfile
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from prepare import ssb_bandpass, SR
from mixtures import mix_at_snr, rms

SNRS = (-10, -5, 0, 5, 10)
# Previously evaluated test-clean speakers (don't reuse as 'new' confirmation).
PRIOR = {"1089", "1188", "121", "1221", "1284", "1320", "1580", "1995",
         "908", "7176", "7729", "8224", "8230", "8455", "8463", "8555"}


def create(test_tar, output, n_speakers=8, seed=20261108):
    output.mkdir(parents=True, exist_ok=True)
    with tarfile.open(test_tar, 'r:gz') as tar:
        members = {m.name: m for m in tar.getmembers() if m.name.endswith('.flac')}
        speakers = sorted({name.split('/')[-3] for name in members} - PRIOR)
        if len(speakers) < n_speakers:
            raise ValueError(f'Only {len(speakers)} eligible new test speakers')
        rng = np.random.default_rng(seed)
        chosen = [str(x) for x in rng.choice(speakers, size=n_speakers, replace=False)]
        transcripts = {}
        for m in tar.getmembers():
            if m.name.endswith('.trans.txt') and m.name.split('/')[-3] in chosen:
                with tar.extractfile(m) as handle:
                    for line in handle.read().decode('utf8').splitlines():
                        parts = line.strip().split(maxsplit=1)
                        if len(parts) == 2:
                            transcripts[parts[0]] = parts[1]
        rows = []
        for si, speaker in enumerate(chosen):
            candidates = sorted(k for k in members if k.split('/')[-3] == speaker)
            rng.shuffle(candidates)
            audio = []
            utterances = []
            n = 0
            for k in candidates:
                data = tar.extractfile(members[k]).read()
                x, fs = sf.read(io.BytesIO(data), dtype='float32', always_2d=False)
                if x.ndim > 1:
                    x = x.mean(axis=1)
                if fs != SR:
                    # LibriSpeech FLAC is 16 kHz; resample exactly and record the fact.
                    import math
                    g = math.gcd(fs, SR)
                    x = resample_poly(x, SR // g, fs // g).astype('float32')
                x = ssb_bandpass(x)
                peak = float(np.max(np.abs(x)))
                if peak > .35:
                    x *= .35 / peak
                identifier = Path(k).stem
                if identifier not in transcripts:
                    raise ValueError(f'Missing ground truth: {identifier}')
                audio.extend((np.zeros(round(.35 * SR), 'float32'), x))
                utterances.append({'id': identifier, 'text': transcripts[identifier]})
                n += int(.35 * SR) + len(x)
                if n >= 20 * SR:
                    break
            clean = np.concatenate(audio).astype('float32')
            # Actual length = full selected utterances; all processors receive exactly same input.
            for snr_db in SNRS:
                srng = np.random.default_rng(seed + si * 1009 + (snr_db + 20) * 131)
                white = srng.standard_normal(len(clean)).astype('float32')
                noise = ssb_bandpass(white)
                mixed, scale = mix_at_snr(clean, noise, snr_db)
                # Four seconds of noise-only lead, matched amplitude and waveform seed.
                lead = ssb_bandpass(srng.standard_normal(4 * SR).astype('float32')) * scale
                input_audio = np.concatenate([lead, mixed]).astype('float32')
                stem = f'speaker_{speaker}_snr_{snr_db:+d}'
                sf.write(output / f'{stem}.wav', input_audio, SR, subtype='FLOAT')
                rows.append({'name': stem, 'speaker': speaker, 'snr_db': snr_db,
                             'reference': ' '.join(u['text'] for u in utterances),
                             'utterances': [u['id'] for u in utterances],
                             'speech_s': len(clean) / SR, 'preroll_s': 4.0,
                             'input': f'{stem}.wav'})
    (output / 'evaluation_manifest.json').write_text(json.dumps({
        'source': str(test_tar), 'seed': seed, 'speaker_ids': chosen, 'excluded_previous': sorted(PRIOR),
        'snrs_db': list(SNRS), 'notes': 'Synthetic held-out bandpassed Gaussian. No QSB. No real-radio transcription claims.',
        'rows': rows}, indent=2))
    return rows


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--test-tar', type=Path, required=True)
    p.add_argument('--output', type=Path, default=Path('evaluation'))
    p.add_argument('--n-speakers', type=int, default=8)
    p.add_argument('--seed', type=int, default=20261108)
    args = p.parse_args()
    x = create(args.test_tar, args.output, args.n_speakers, args.seed)
    print('Generated', len(x), 'matched held-out acoustic clips')