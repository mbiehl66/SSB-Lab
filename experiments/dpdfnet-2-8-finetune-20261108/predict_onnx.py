#!/usr/bin/env python3
"""Generate matched 8 kHz streamed DPDFNet predictions from a user-selected ONNX.

Uses exactly the official CEVA inference frontend and causal state handling;
no dry mixing. Frozen experimental SNR-dependent suppression caps by default. Preserves input WAV
basenames for the paired ASR scorer and records real-time factors.
"""
import argparse
import csv
import json
import sys
from pathlib import Path
import numpy as np
import soundfile as sf
from suppression_policy import ceiling_db, suppression_floor


def predict(official_repo, onnx_path, manifest_path, output_dir, cap_policy='frozen'):
    sys.path.insert(0, str(official_repo.resolve()))
    from onnx_model.infer_dpdfnet_onnx import (build_session, infer_win_len,
        load_initial_state_from_metadata, enhance_file_onnx)
    session = build_session(onnx_path)
    meta = session.get_modelmeta().custom_metadata_map
    if int(meta.get('sample_rate', 0)) != 8000:
        raise ValueError('Expected 8-kHz ONNX metadata with native sample_rate=8000')
    win_len = infer_win_len(session, 8000)
    init_state = load_initial_state_from_metadata(session)
    if cap_policy not in ('frozen', 'none'):
        raise ValueError('cap_policy must be frozen or none')
    rows = json.loads(manifest_path.read_text())['rows']
    source = manifest_path.parent
    output_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for item in rows:
        name = item['input']
        src = source / name
        target = output_dir / name
        frames, shape, elapsed, frame_ms, rtf = enhance_file_onnx(
            session, init_state, 8000, win_len, src, target, None)
        raw, sr = sf.read(src, dtype='float32')
        rendered, rate = sf.read(target, dtype='float32')
        if sr != 8000 or rate != 8000 or len(rendered) != len(raw):
            raise ValueError(f'Unexpected inference length or rate in {target}')
        if not np.isfinite(rendered).all():
            raise ValueError(f'Non-finite generated audio in {target}')
        cap = ceiling_db(item['snr_db']) if cap_policy == 'frozen' else None
        if cap is not None:
            rendered = suppression_floor(raw, rendered, cap)
            sf.write(target, rendered, sr, subtype='FLOAT')
        results.append({'name': name, 'snr_db': item['snr_db'], 'cap_policy': cap_policy, 'cap_db': cap, 'frames': frames, 'inference_seconds': elapsed,
                        'frame_ms': frame_ms, 'rtf': rtf, 'state_shape': str(shape)})
        print(f'{name}: RTF={rtf:.3f}, cap_db={cap}, duration={len(rendered)/sr:.1f}s', flush=True)
    with (output_dir / 'inference_rtf.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
    return results


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--official-repo', type=Path, required=True)
    p.add_argument('--onnx', type=Path, required=True)
    p.add_argument('--manifest', type=Path, default=Path('evaluation/evaluation_manifest.json'))
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--cap-policy', choices=('frozen','none'), default='frozen',
                   help='Frozen research SNR-specific post-model floor (known synthetic SNR); none for ablation.')
    a = p.parse_args()
    predict(a.official_repo, a.onnx, a.manifest, a.output, a.cap_policy)


if __name__ == '__main__':
    main()