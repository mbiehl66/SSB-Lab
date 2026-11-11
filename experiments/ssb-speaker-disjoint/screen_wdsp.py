"""Stage A: WDSP Standard parameter screening on development speakers (objective proxy).

Full 4x4x5 = 80-combination grid (mask_floor x attack_ms x release_ms) is evaluated,
but scored with a signal-level objective instead of ASR WER, because ASR over the
whole grid is not tractable. Shortlist goes to Stage B (ASR, beam=1) and then to
Stage C (frozen configs, beam=5).

Axes and semantics read from WDSP 2.11 source (setters in nnet.c):
  mask_floor  dB   setFloor_nnet    default -20.0
  attack_ms   ms   setSmooth_nnet   default 0.0 (no smoothing)
  release_ms  ms   setSmooth_nnet   default 0.0
  tau         s    setTau_nnet      default 2.0
  alpha       -    setAlpha_nnet    default 1.0
  knee_db     dB   setKnee_nnet     default 10.0 (inactive while alpha == 1)

Objective per (clip, combo), evaluated on a scored-region-anchored window:
  snri_db              SDR(processed noisy) - SDR(raw noisy)  [higher better]
  clean_distortion_db  SDR(processed clean) vs clean          [higher = less damage]
  noise_att_db         RMS change on speech-free noise       [more negative = more suppression]
  noise_burst_ratio    max/median frame RMS of processed noise [insertion-risk proxy]

Sharding avoids a single hung pool taking down the run:
  python screen_wdsp.py --shard 0 --nshards 6
Then `python screen_wdsp.py --merge` builds the combined CSV.
"""
import csv, io, json, time, itertools, zipfile, argparse, sys
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfilt, resample_poly
import soundfile as sf

LAB = Path(__file__).resolve().parent.parent.parent
WDSP_DIR = LAB / 'experiments/wdsp-gaussian-20261107/linux'
ARCHIVE = Path('/Users/mbiehl/Downloads/LibriSpeech/flac version/SSB_LibriSpeech_FLAC_part_04.zip')
OUT = LAB / 'work/gaussian_eval/ssb_disjoint_results/screening'

BAND_SOS = butter(5, [300, 3100], btype='bandpass', fs=8000, output='sos')

DEV_SPEAKERS = [
    ('121', 'test_121_121726_0000'),
    ('1221', 'test_1221_135767_0001'),
    ('1284', 'test_1284_134647_0000'),
    ('1995', 'test_1995_1837_0000'),
    ('2830', 'test_2830_3980_0000'),
    ('2961', 'test_2961_961_0001'),
]

FLOORS = [-20.0, -18.0, -16.0, -14.0, -12.0]
ATTACKS = [5.0, 10.0, 20.0, 50.0]
RELEASES = [20.0, 50.0, 100.0, 200.0]
TAU, ALPHA, KNEE = 2.0, 1.0, 10.0
SNR_DB = 0.0
NOISE_SEED = 424242

_lib = None
_C = None


def init_wdsp():
    global _lib, _C
    import ctypes as C
    _C = C
    P = C.c_double
    lib = C.CDLL(str(WDSP_DIR / 'libwdsp_nnr.so'))
    lib.create_nnr.argtypes = [C.c_int, C.c_int, C.c_int, C.POINTER(P), C.POINTER(P), C.c_int, P, C.c_int]
    lib.create_nnr.restype = C.c_void_p
    lib.setModel_nnr.argtypes = [C.c_void_p, C.c_int]
    lib.setModel_nnr.restype = C.c_int
    lib.getDelay_nnr.argtypes = [C.c_void_p]
    lib.getDelay_nnr.restype = C.c_int
    lib.xnnr.argtypes = [C.c_void_p, C.c_int]
    lib.destroy_nnr.argtypes = [C.c_void_p]
    lib.wdsp_set_params_nnr.argtypes = [C.c_void_p] + [P] * 6
    lib.SetNNRModelPathSlot.argtypes = [C.c_int, C.c_char_p]
    for s in (0, 1):
        lib.SetNNRModelPathSlot(s, str(WDSP_DIR / f'wdsp_nnr_{s}.bin').encode())
    _lib = lib


def load_clip(clip_id):
    z = zipfile.ZipFile(str(ARCHIVE))
    x, sr = sf.read(io.BytesIO(z.read(f'SSB_LibriSpeech_FLAC_75s/test/{clip_id}.flac')), dtype='float32')
    assert sr == 16000
    return resample_poly(x, 1, 2).astype(np.float64)


def make_signals(clip_id, eval_start_s, window_sec):
    """Clean bandpassed speech, noisy mixture, and matched noise-only, windowed."""
    clean = load_clip(clip_id)
    speech = sosfilt(BAND_SOS, clean).astype(np.float64)
    rng = np.random.default_rng(NOISE_SEED)
    noise = sosfilt(BAND_SOS, rng.standard_normal(len(clean)).astype(np.float32)).astype(np.float64)
    a = int(eval_start_s * 8000)
    b = min(len(clean), a + int(window_sec * 8000))
    rms_s = np.sqrt(np.mean(speech[a:b] ** 2))
    rms_n = np.sqrt(np.mean(noise[a:b] ** 2))
    noise = noise * (rms_s / max(rms_n, 1e-12) * 10 ** (-SNR_DB / 20.0))
    # Trim to the window, keeping 3 s of pre-roll for model state.
    lo = max(0, a - 3 * 8000)
    return speech[lo:b], speech[lo:b] + noise[lo:b], noise[lo:b], a - lo


def wdsp_run(x8, floor, att, rel, slot=0, block=256):
    C = _C
    P = C.c_double
    x16 = resample_poly(x8, 2, 1)
    inp = np.zeros(2 * block)
    out = np.zeros_like(inp)
    h = _lib.create_nnr(1, 0, block,
                        inp.ctypes.data_as(C.POINTER(P)),
                        out.ctypes.data_as(C.POINTER(P)), 16000, floor, 0)
    if not h:
        raise RuntimeError('create_nnr NULL')
    try:
        _lib.wdsp_set_params_nnr(h, floor, att, rel, TAU, ALPHA, KNEE)
        if slot:
            _lib.setModel_nnr(h, slot)
        delay = _lib.getDelay_nnr(h) - block
        n = len(x16)
        padded = np.pad(x16, (0, delay + block + ((block - (n + delay) % block) % block)))
        buf = np.zeros(len(padded))
        for j in range(0, len(padded), block):
            inp[::2] = padded[j:j + block]
            inp[1::2] = 0.0
            _lib.xnnr(h, 0)
            buf[j:j + block] = out[::2]
        return resample_poly(buf[delay:delay + n], 1, 2)[:len(x8)]
    finally:
        _lib.destroy_nnr(h)


def evaluate(job):
    clip_id, sid, floor, att, rel, eval_start_s, window_sec = job
    speech, noisy, noise, a = make_signals(clip_id, eval_start_s, window_sec)

    def si_sdr(ref, est):
        """Scale-invariant SDR on the scored region (denoisers attenuate globally)."""
        r = ref[a:]
        e = est[a:]
        s = np.dot(e, r) / max(np.dot(r, r), 1e-20)
        tgt = s * r
        return 10 * np.log10(np.sum(tgt ** 2) / max(np.sum((e - tgt) ** 2), 1e-20)), s

    p_noisy = wdsp_run(noisy, floor, att, rel)
    p_clean = wdsp_run(speech, floor, att, rel)
    p_noise = wdsp_run(noise, floor, att, rel)

    raw_si, _ = si_sdr(speech, noisy)
    proc_si, gain = si_sdr(speech, p_noisy)
    clean_si, _ = si_sdr(speech, p_clean)
    seg = p_noise[a:]
    fr = np.sqrt(np.mean(seg[:len(seg) // 320 * 320].reshape(-1, 320) ** 2, axis=1) + 1e-20)
    return {
        'clip_id': clip_id, 'speaker_id': sid, 'floor_db': floor,
        'attack_ms': att, 'release_ms': rel,
        'raw_si_sdr_db': float(raw_si),
        'proc_si_sdr_db': float(proc_si),
        'snri_db': float(proc_si - raw_si),
        'clean_distortion_db': float(clean_si),
        'output_gain_db': float(20 * np.log10(max(abs(gain), 1e-12))),
        'noise_att_db': float(20 * np.log10(max(np.sqrt(np.mean(seg ** 2)), 1e-20) /
                                          max(np.sqrt(np.mean(noise[a:] ** 2)), 1e-20))),
        'noise_burst_ratio': float(fr.max() / max(np.median(fr), 1e-20)),
    }


def convention():
    return {
        'grid': {'mask_floor_db': FLOORS, 'attack_ms': ATTACKS, 'release_ms': RELEASES,
                 'tau': TAU, 'alpha': ALPHA, 'knee_db': KNEE},
        'snr_db': SNR_DB, 'noise_seed': NOISE_SEED,
        'speakers': DEV_SPEAKERS,
        'definition': {
            'snri_db': 'SDR(processed noisy) - SDR(raw noisy), scored region',
            'clean_distortion_db': 'SDR(processed clean, clean), scored region',
            'noise_att_db': '20log10(rms(processed noise)/rms(noise)), scored region',
            'noise_burst_ratio': 'max/median 40 ms frame RMS of processed noise',
        },
    }


def run_shard(shard, nshards, window_sec, combos_limit=None):
    OUT.mkdir(parents=True, exist_ok=True)
    z = zipfile.ZipFile(str(ARCHIVE))
    bounds = list(csv.DictReader(io.TextIOWrapper(z.open('SSB_LibriSpeech_FLAC_75s/utterance_boundaries.csv'), encoding='utf-8')))

    def eval_start(cid):
        s = [b for b in bounds if b['clip_id'] == cid and b.get('scored') == '1']
        return float(s[0]['start_s'])

    combos = list(itertools.product(FLOORS, ATTACKS, RELEASES))
    if combos_limit:
        combos = combos[:combos_limit]
    jobs = [(cid, sid, f, a, r, eval_start(cid), window_sec)
            for sid, cid in DEV_SPEAKERS for f, a, r in combos]
    jobs = jobs[shard::nshards]

    init_wdsp()
    rows, t0 = [], time.time()
    out_path = OUT / f'stage_a_shard{shard}.csv'
    for i, job in enumerate(jobs, 1):
        try:
            rows.append(evaluate(job))
        except Exception as e:
            print('ERROR', job[:4], repr(e), flush=True)
        if i % 5 == 0 or i == len(jobs):
            with open(out_path, 'w', newline='') as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader(); w.writerows(rows)
            print(f'  shard{shard} {i}/{len(jobs)} jobs {time.time()-t0:.0f}s', flush=True)
    (OUT / f'stage_a_shard{shard}.json').write_text(json.dumps(convention(), indent=2))
    print(f'shard{shard} done {len(rows)} rows', flush=True)


def merge():
    files = sorted(OUT.glob('stage_a_shard*.csv'))
    rows = []
    for p in files:
        rows += list(csv.DictReader(open(p)))
    print(f'merged {len(rows)} rows from {len(files)} shards')
    with open(OUT / 'stage_a_per_clip.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)

    keys = ['floor_db', 'attack_ms', 'release_ms']
    agg = {}
    for r in rows:
        k = tuple(float(r[x]) for x in keys)
        agg.setdefault(k, []).append(r)
    out_rows = []
    for k, rs in agg.items():
        out_rows.append({
            'floor_db': k[0], 'attack_ms': k[1], 'release_ms': k[2], 'n_clips': len(rs),
            'mean_snri_db': float(np.mean([float(r['snri_db']) for r in rs])),
            'mean_proc_sdr_db': float(np.mean([float(r['proc_sdr_db']) for r in rs])),
            'mean_clean_distortion_db': float(np.mean([float(r['clean_distortion_db']) for r in rs])),
            'mean_noise_att_db': float(np.mean([float(r['noise_att_db']) for r in rs])),
            'mean_noise_burst_ratio': float(np.mean([float(r['noise_burst_ratio']) for r in rs])),
        })
    out_rows.sort(key=lambda r: -r['mean_snri_db'])
    with open(OUT / 'stage_a_combos.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
        w.writeheader(); w.writerows(out_rows)
    print(f"{'floor':>6}{'att':>5}{'rel':>5}{'SNRi':>8}{'cleanD':>8}{'noiseAtt':>9}{'burst':>7}")
    for r in out_rows[:15]:
        print(f"{r['floor_db']:6.1f}{r['attack_ms']:5.0f}{r['release_ms']:5.0f}"
              f"{r['mean_snri_db']:8.2f}{r['mean_clean_distortion_db']:8.2f}"
              f"{r['mean_noise_att_db']:9.2f}{r['mean_noise_burst_ratio']:7.2f}")


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--shard', type=int, default=0)
    p.add_argument('--nshards', type=int, default=1)
    p.add_argument('--window-sec', type=float, default=30.0)
    p.add_argument('--combos', type=int, default=None)
    p.add_argument('--merge', action='store_true')
    a = p.parse_args()
    if a.merge:
        merge()
    else:
        run_shard(a.shard, a.nshards, a.window_sec, a.combos)
