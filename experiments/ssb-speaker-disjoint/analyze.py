"""Analysis of speaker-disjoint evaluation results.

Consumes observations.csv from a results directory and reports:
  pooled WER by condition x SNR, deltas vs unprocessed and vs DPDFNet-2,
  S/D/I breakdown, first-word recognition rate, insertion-burst flags,
  speaker-cluster bootstrap CIs for differences, and the Step-4 decision gate.

Usage: python analyze.py <results_dir> [--ref dpdfnet2]
"""
import sys, csv, json
from pathlib import Path
import numpy as np

LAB = Path(__file__).resolve().parent.parent.parent


def load(d):
    rows = list(csv.DictReader(open(Path(d) / 'observations.csv')))
    for r in rows:
        for k in ('snr_db', 'S', 'D', 'I', 'WER_pct', 'reference_words', 'actual_eval_snr_db'):
            r[k] = float(r[k])
        for k in ('first_word_hit', 'noise_seed'):
            r[k] = int(float(r.get(k, 0)))
    return rows


def pooled(rows, cond, snr=None):
    s = [r for r in rows if r['condition'] == cond and (snr is None or r['snr_db'] == snr)]
    if not s:
        return None
    S = sum(r['S'] for r in s); D = sum(r['D'] for r in s); I = sum(r['I'] for r in s)
    N = sum(r['reference_words'] for r in s)
    return {'cond': cond, 'snr': snr, 'S': S, 'D': D, 'I': I, 'N': N,
            'wer': 100 * (S + D + I) / max(N, 1),
            'first_word': sum(r['first_word_hit'] for r in s) / max(len(s), 1),
            'clips': len(s), 'speakers': len({r['speaker_id'] for r in s})}


def cluster_bootstrap(rows, cond_a, cond_b, snr, n_boot=2000, seed=12345):
    """Paired speaker-cluster bootstrap of WER difference (a - b) at one SNR.

    Pairs on (speaker, clip, snr, seed) because every condition sees the same mixtures.
    """
    rng = np.random.default_rng(seed)
    sub = [r for r in rows if r['snr_db'] == snr and r['condition'] in (cond_a, cond_b)]
    pairs = {}
    for r in sub:
        key = (r['speaker_id'], r['clip_id'], r['noise_seed'])
        pairs.setdefault(key, {})[r['condition']] = r
    keys = [k for k, v in pairs.items() if cond_a in v and cond_b in v]
    if not keys:
        return None
    speakers = sorted({k[0] for k in keys})
    by_spk = {s: [k for k in keys if k[0] == s] for s in speakers}

    def diff_for(sel_keys):
        ea = sum(pairs[k][cond_a]['S'] + pairs[k][cond_a]['D'] + pairs[k][cond_a]['I'] for k in sel_keys)
        eb = sum(pairs[k][cond_b]['S'] + pairs[k][cond_b]['D'] + pairs[k][cond_b]['I'] for k in sel_keys)
        n = sum(pairs[k][cond_a]['reference_words'] for k in sel_keys)
        return 100 * (ea - eb) / max(n, 1)

    point = diff_for(keys)
    boots = []
    for _ in range(n_boot):
        sel_spk = rng.choice(speakers, size=len(speakers), replace=True)
        sel = [k for s in sel_spk for k in by_spk[s]]
        boots.append(diff_for(sel))
    boots = np.array(boots)
    return {'diff': point, 'lo': float(np.percentile(boots, 2.5)),
            'hi': float(np.percentile(boots, 97.5)), 'n_speakers': len(speakers)}


def main():
    d = Path(sys.argv[1])
    ref = 'dpdfnet2'
    if '--ref' in sys.argv:
        ref = sys.argv[sys.argv.index('--ref') + 1]
    rows = load(d)
    conds = sorted({r['condition'] for r in rows})
    snrs = sorted({r['snr_db'] for r in rows})

    print(f'Conditions: {conds}')
    print(f'SNRs: {snrs}\n')

    print('=== Pooled WER by condition x SNR ===')
    hdr = f"{'condition':32s}" + ''.join(f'{s:+7.1f}' for s in snrs)
    print(hdr)
    table = {}
    for c in conds:
        vals = []
        for s in snrs:
            p = pooled(rows, c, s)
            table[(c, s)] = p
            vals.append(f"{p['wer']:7.2f}" if p else '    n/a')
        print(f'{c:32s}' + ''.join(vals))

    print('\n=== Delta vs unprocessed (negative is better) ===')
    print(hdr)
    for c in conds:
        if c == 'unprocessed':
            continue
        vals = []
        for s in snrs:
            a, b = table.get((c, s)), table.get(('unprocessed', s))
            vals.append(f"{a['wer']-b['wer']:7.2f}" if a and b else '    n/a')
        print(f'{c:32s}' + ''.join(vals))

    print(f'\n=== Delta vs {ref} (negative is better) ===')
    print(hdr)
    for c in conds:
        if c == ref:
            continue
        vals = []
        for s in snrs:
            a, b = table.get((c, s)), table.get((ref, s))
            vals.append(f"{a['wer']-b['wer']:7.2f}" if a and b else '    n/a')
        print(f'{c:32s}' + ''.join(vals))

    print('\n=== S / D / I breakdown (all SNRs pooled) ===')
    print(f"{'condition':32s}{'S':>7}{'D':>7}{'I':>7}{'WER':>8}{'firstW':>8}")
    for c in conds:
        p = pooled(rows, c)
        print(f"{c:32s}{p['S']:7.0f}{p['D']:7.0f}{p['I']:7.0f}{p['wer']:8.2f}{p['first_word']:8.3f}")

    print('\n=== Insertion-burst clips (I > 50) ===')
    burst = {}
    for r in rows:
        if r['I'] > 50:
            burst.setdefault(r['condition'], []).append((r['clip_id'], int(r['snr_db']), int(r['I'])))
    for c in conds:
        b = burst.get(c, [])
        print(f'  {c:32s} {len(b):3d} clips', (f'e.g. {b[:3]}' if b else ''))

    print('\n=== Speaker-cluster bootstrap (95% CI of WER difference) ===')
    for s in snrs:
        for c in conds:
            if c in ('unprocessed', ref):
                continue
            r = cluster_bootstrap(rows, c, ref, s)
            if r:
                sig = 'yes' if (r['lo'] > 0 or r['hi'] < 0) else 'no'
                print(f"  SNR {s:+5.1f}  {c:30s} vs {ref}: "
                      f"{r['diff']:+6.2f} pp [{r['lo']:+6.2f}, {r['hi']:+6.2f}] "
                      f"speakers={r['n_speakers']} significant={sig}")

    print('\n=== Step 4 decision gate (target SNR band 0 ±2.5 dB) ===')
    band = [s for s in snrs if abs(s) <= 2.5]
    for c in conds:
        if c in ('unprocessed', ref):
            continue
        gains = []
        adjacent_ok = True
        insertion_ok = True
        for s in band:
            a, b = table.get((c, s)), table.get((ref, s))
            if a and b:
                gains.append(b['wer'] - a['wer'])
        for s in (min(snrs),) + tuple(snrs):
            pass
        # adjacent-SNR regression check: any SNR where condition is > 2 pp worse than ref
        for s in snrs:
            a, b = table.get((c, s)), table.get((ref, s))
            if a and b and a['wer'] - b['wer'] > 2.0:
                adjacent_ok = False
        low = [s for s in snrs if s <= -5]
        for s in low:
            a = table.get((c, s))
            if a and a['I'] / max(a['N'], 1) > 0.10:
                insertion_ok = False
        verdict = (bool(gains) and min(gains) > 0 and adjacent_ok and insertion_ok)
        print(f"  {c:30s} band_gain={['%.2f' % g for g in gains]} "
              f"no_adjacent_regression={adjacent_ok} insertion_stable={insertion_ok} "
              f"=> {'QUALIFIES' if verdict else 'does not qualify'}")


if __name__ == '__main__':
    main()
