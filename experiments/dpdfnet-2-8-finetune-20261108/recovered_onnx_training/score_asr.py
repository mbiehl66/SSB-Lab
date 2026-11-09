#!/usr/bin/env python3
"""Compute paired Whisper WER/WRR with full S/D/I trace, no trimming by default.

Provide raw evaluation clips under --audio-dir for raw, or enhanced WAVs using
identical stems after running the actual model; this script NEVER invents
missing predictions.  ASR is only executed for WAVs that exist.
"""
import argparse
import csv
import json
import re
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly


def normalize(s):
    return re.sub(r'[^A-Z0-9 ]+', ' ', s.upper()).split()


def edits(ref, hyp):
    # Levenshtein traceback with substitution, deletion, insertion counts.
    a, b = normalize(ref), normalize(hyp)
    d = [[0] * (len(b)+1) for _ in range(len(a)+1)]
    back = [[None] * (len(b)+1) for _ in range(len(a)+1)]
    for i in range(1, len(a)+1): d[i][0], back[i][0] = i, 'D'
    for j in range(1, len(b)+1): d[0][j], back[0][j] = j, 'I'
    for i in range(1, len(a)+1):
        for j in range(1, len(b)+1):
            candidates = [(d[i-1][j-1]+int(a[i-1]!=b[j-1]), 'C' if a[i-1]==b[j-1] else 'S'),
                          (d[i-1][j]+1, 'D'), (d[i][j-1]+1, 'I')]
            d[i][j], back[i][j] = min(candidates, key=lambda q: q[0])
    s = delete = insert = 0
    i, j = len(a), len(b)
    while i or j:
        op = back[i][j]
        if op == 'C': i -= 1; j -= 1
        elif op == 'S': s += 1; i -= 1; j -= 1
        elif op == 'D': delete += 1; i -= 1
        elif op == 'I': insert += 1; j -= 1
        else: raise AssertionError((i, j, op))
    return {'N': len(a), 'S': s, 'D': delete, 'I': insert}


def score(manifest, directory, output, model_path=None):
    from faster_whisper import WhisperModel
    source = json.loads(Path(manifest).read_text())
    model = WhisperModel(str(model_path) if model_path else 'base.en', device='cpu', compute_type='int8')
    output.mkdir(parents=True, exist_ok=True)
    detail = []
    for item in source['rows']:
        audio_file = Path(directory) / item['input']
        if not audio_file.exists():
            raise FileNotFoundError(f'Missing processed paired clip {audio_file}')
        samples, sample_rate = sf.read(audio_file, dtype='float32')
        if sample_rate != 8000 or samples.ndim != 1:
            raise ValueError(f'Expected mono 8 kHz: {audio_file}')
        pre = int(round(float(item.get('preroll_s', 0)) * sample_rate))
        asr_audio = resample_poly(samples[pre:], 2, 1).astype(np.float32)
        segments, _ = model.transcribe(asr_audio, language='en', beam_size=2, vad_filter=False,
                                        condition_on_previous_text=False, temperature=0)
        transcription = ' '.join(s.text for s in segments)
        record = {'name': item['name'], 'speaker': item['speaker'], 'snr_db': item['snr_db'],
                  'ref': item['reference'], 'hyp': transcription,
                  **edits(item['reference'], transcription)}
        detail.append(record)
    with (output / 'per_clip.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(detail[0])); w.writeheader(); w.writerows(detail)
    aggregate = []
    for snr in sorted({r['snr_db'] for r in detail}):
        group = [r for r in detail if r['snr_db'] == snr]
        totals = {key: sum(r[key] for r in group) for key in ('N','S','D','I')}
        aggregate.append({'snr_db': snr, 'speakers': len(group), **totals,
                          'WER_pct': 100 * (totals['S'] + totals['D'] + totals['I']) / totals['N'],
                          'WRR_pct': 100 * (totals['N'] - totals['S'] - totals['D']) / totals['N']})
    with (output / 'by_snr.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(aggregate[0])); w.writeheader(); w.writerows(aggregate)
    for row in aggregate:
        print(json.dumps(row))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--manifest', type=Path, default=Path('evaluation/evaluation_manifest.json'))
    p.add_argument('--audio-dir', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--model-path', type=Path, help='Offline faster-whisper base.en model directory')
    args = p.parse_args()
    score(args.manifest, args.audio_dir, args.output, args.model_path)