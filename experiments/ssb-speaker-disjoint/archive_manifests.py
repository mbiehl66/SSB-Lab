"""Step 2 acceptance artifacts: speaker list, seed enumeration, SNR calibration table,
and SHA-256 of every generated mixture. No denoiser and no ASR are involved.

Outputs under work/gaussian_eval/ssb_disjoint_results/protocol/:
  config.json            frozen protocol configuration + ASR config + hashes
  mixtures.csv           one row per (clip, snr, seed) with measured SNR + SHA-256
"""
import csv, hashlib, json, sys, zlib
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_eval as re_

LAB = Path(__file__).resolve().parent.parent.parent
OUT = LAB / 'work/gaussian_eval/ssb_disjoint_results/protocol'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    mani, bounds = re_.load_manifest_and_bounds(re_.ARCHIVE)
    bounds_by = {}
    for b in bounds:
        if b.get('scored') == '1':
            bounds_by.setdefault(b['clip_id'], []).append(b)

    rows = []
    for group, speakers in (('development', re_.DEVELOPMENT_SPEAKERS),
                            ('confirmation', re_.CONFIRMATION_SPEAKERS)):
        for sid, clips in speakers:
            for clip_id in clips:
                clean = re_.load_clip_from_zip(re_.ARCHIVE, clip_id)
                eval_start_s = float(bounds_by[clip_id][0]['start_s'])
                ref_text = ' '.join(b['reference_text'] for b in bounds_by[clip_id])
                a = int(round(eval_start_s * 8000))
                speech = re_.prepare_mixed(clean, None, None)

                for snr in re_.SNR_LEVELS:
                    for seed_i in range(re_.NOISE_SEEDS_PER_SNR):
                        # Must mirror run_evaluation seed derivation exactly.
                        seed_val = zlib.crc32(f'{sid}|{clip_id}|{snr}|{seed_i}'.encode())
                        rng = np.random.default_rng(seed_val)
                        mixed = re_.prepare_mixed(clean, snr, rng, interval_start=a)
                        noise = mixed - speech
                        meas = 20 * np.log10(
                            np.sqrt(np.mean(speech[a:].astype(np.float64) ** 2)) /
                            np.sqrt(np.mean(noise[a:].astype(np.float64) ** 2)))
                        rows.append({
                            'split_group': group,
                            'speaker_id': sid,
                            'clip_id': clip_id,
                            'snr_db': snr,
                            'noise_seed_index': seed_i,
                            'rng_seed': seed_val,
                            'eval_start_s': eval_start_s,
                            'measured_snr_db': round(float(meas), 4),
                            'clean_sha256': hashlib.sha256(clean.tobytes()).hexdigest(),
                            'mixture_sha256': hashlib.sha256(mixed.tobytes()).hexdigest(),
                            'n_samples': int(len(mixed)),
                            'n_ref_words': len(re_.canonical(ref_text)),
                        })
                print(f'{group} {sid} {clip_id} ok', flush=True)

    with open(OUT / 'mixtures.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)

    cfg = {
        'corpus_archive': str(re_.ARCHIVE),
        'corpus_archive_sha256': hashlib.sha256(re_.ARCHIVE.read_bytes()).hexdigest(),
        'sample_rate': 8000,
        'bandpass': {'type': 'butterworth', 'order': 5, 'low_hz': 300, 'high_hz': 3100,
                     'implementation': 'scipy.signal.sosfilt', 'fs': 8000},
        'noise': {'type': 'white-gaussian', 'bandlimited': True,
                  'calibration': 'full-signal RMS of bandpassed speech',
                  'seeds_per_snr': re_.NOISE_SEEDS_PER_SNR,
                  'seed_derivation': 'zlib.crc32("<speaker>|<clip>|<snr>|<seed_index>")'},
        'snr_levels_db': re_.SNR_LEVELS,
        'development_speakers': {sid: clips for sid, clips in re_.DEVELOPMENT_SPEAKERS},
        'confirmation_speakers_locked': {sid: clips for sid, clips in re_.CONFIRMATION_SPEAKERS},
        'previously_used_speakers_excluded': sorted(re_.PREV_SPEAKERS),
        'asr': {'model': 'faster-whisper base.en (Systran)', 'model_dir': str(re_.WHISPER_DIR),
                'compute_type': 'int8', 'device': 'cpu', 'cpu_threads': 1,
                'beam_sizes': {'primary': 5, 'confirmatory': 1},
                'temperature': 0, 'condition_on_previous_text': False,
                'vad_filter': False, 'word_timestamps': False,
                'scoring_region': 'audio truncated at eval_start_s before decoding'},
        'denoisers': {
            'unprocessed': 'direct 8 kHz path',
            'dpdfnet2': 'dpdfnet StreamEnhancer dpdfnet2_8khz, 800-sample hops, 400-sample alignment',
            'wdsp_standard': 'WDSP 2.11 slot 0, 16 kHz native, delay-compensated',
            'wdsp_premium': 'WDSP 2.11 slot 1, 16 kHz native, delay-compensated',
        },
        'wdsp_parameter_semantics': {
            'mask_floor_db': {'setter': 'setFloor_nnet', 'default': -20.0, 'range': [-60.0, 0.0]},
            'att_ms': {'setter': 'setSmooth_nnet', 'default': 0.0, 'range': [0.0, 500.0]},
            'rel_ms': {'setter': 'setSmooth_nnet', 'default': 0.0, 'range': [0.0, 500.0]},
            'tau': {'setter': 'setTau_nnet', 'default': 2.0, 'range': [0.05, 30.0]},
            'alpha': {'setter': 'setAlpha_nnet', 'default': 1.0, 'range': [0.0, 4.0]},
            'knee_db': {'setter': 'setKnee_nnet', 'default': 10.0, 'range': [0.0, 40.0],
                        'note': 'inactive while alpha == 1.0'},
        },
        'n_mixtures': len(rows),
    }
    (OUT / 'config.json').write_text(json.dumps(cfg, indent=2))
    print(f'\nWrote {OUT/"mixtures.csv"} ({len(rows)} mixtures)')
    print(f'Wrote {OUT/"config.json"}')


if __name__ == '__main__':
    main()
