"""Noise-only attenuation diagnostic for every final condition.

Feeds speech-free bandlimited Gaussian noise (the same realisation/level used for
0 dB mixtures) through each condition and reports RMS attenuation plus 40 ms frame
burstiness, which is the insertion-risk signature seen in Whisper output.

Usage: python noise_only.py [--engines ...] [--clips ...]
"""
import argparse, csv, sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_eval

OUT = run_eval.ROOT / 'ssb_disjoint_results' / 'noise_only'
CLIPS = ['test_121_121726_0000', 'test_1221_135767_0001', 'test_1284_134647_0000']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--engines', nargs='+',
                    default=['unprocessed', 'dpdfnet2', 'wdsp_standard'])
    ap.add_argument('--clips', nargs='+', default=CLIPS)
    ap.add_argument('--out-name', default='noise_only')
    a = ap.parse_args()

    out_dir = run_eval.ROOT / 'ssb_disjoint_results' / a.out_name
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for clip_id in a.clips:
        meta = run_eval.clip_metadata(clip_id)
        clean = run_eval.load_clip_from_zip(clip_id)
        speech = run_eval.prepare_mixed(clean, None, None)
        istart = round(meta['eval_start_s'] * 8000)
        rng = np.random.default_rng(424242)
        noise = run_eval.sosfilt(run_eval.BAND_SOS,
                                 rng.standard_normal(len(speech)).astype(np.float32)).astype(np.float32)
        rms_s = np.sqrt(np.mean(speech[istart:].astype(np.float64) ** 2))
        rms_n = np.sqrt(np.mean(noise[istart:].astype(np.float64) ** 2))
        noise = noise * (rms_s / max(rms_n, 1e-12))   # same level as the 0 dB mixture

        for eng in a.engines:
            y = run_eval.apply_engine(eng, noise)
            seg = np.asarray(y[istart:], dtype=np.float64)
            att = 20 * np.log10(max(np.sqrt(np.mean(seg ** 2)), 1e-20) /
                                max(np.sqrt(np.mean(noise[istart:].astype(np.float64) ** 2)), 1e-20))
            fr = np.sqrt(np.mean(seg[:len(seg) // 320 * 320].reshape(-1, 320) ** 2, axis=1) + 1e-20)
            rows.append({'clip_id': clip_id, 'speaker_id': meta['speaker_id'],
                         'condition': eng, 'noise_att_db': round(float(att), 3),
                         'burst_ratio': round(float(fr.max() / max(np.median(fr), 1e-20)), 3)})
            print(f'{clip_id} {eng:45s} att {att:+7.2f} dB  burst {rows[-1]["burst_ratio"]:.2f}', flush=True)

    with open(out_dir / 'noise_only.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)

    print('\nmean by condition:')
    for eng in a.engines:
        rs = [r for r in rows if r['condition'] == eng]
        print(f"  {eng:45s} att {np.mean([r['noise_att_db'] for r in rs]):+7.2f} dB  "
              f"burst {np.mean([r['burst_ratio'] for r in rs]):.2f}")


if __name__ == '__main__':
    main()
