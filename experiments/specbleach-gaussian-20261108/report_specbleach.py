"""Build REPORT.md for the libspecbleach study from its confirmation CSVs.

Reuses the table/pooling/bootstrap helpers from the WDSP study so both studies
are formatted and gated identically.
"""
import csv, json, sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(LAB / 'experiments/ssb-speaker-disjoint'))
import finalize as F  # noqa: E402

R = LAB / 'work/gaussian_eval/ssb_disjoint_results'
OUT = Path(__file__).resolve().parent / 'REPORT.md'


def trimmed_pooled(rows, cond, snr, drop=1):
    """Pool a bucket after discarding its `drop` worst samples (by sample WER)."""
    sel = [r for r in rows if r['condition'] == cond and r['snr_db'] == snr]
    if not sel:
        return None
    per = {}
    for r in sel:
        k = (r['clip_id'], r['noise_seed'])
        e = per.setdefault(k, {'err': 0.0, 'n': 0.0})
        e['err'] += r['S'] + r['D'] + r['I']
        e['n'] += r['reference_words']
    samples = sorted(per.items(), key=lambda kv: kv[1]['err'] / max(kv[1]['n'], 1))
    kept = samples[:max(len(samples) - drop, 1)]
    err = sum(v['err'] for _, v in kept)
    n = sum(v['n'] for _, v in kept)
    return {'wer': 100 * err / max(n, 1), 'n_samples': len(samples), 'kept': len(kept),
            'dropped_wer': (100 * samples[-1][1]['err'] / max(samples[-1][1]['n'], 1))
            if len(samples) > len(kept) else None}


_orig_label = F.label


def label(c):
    if c.startswith('specbleach'):
        if ':' not in c:
            return 'specbleach (default)'
        kv = dict(p.split('=', 1) for p in c.split(':', 1)[1].split(','))
        g = float(kv.get('reduction_gain', 0.1))
        bits = [f'gain {g:.3f} ({20*__import__("math").log10(g):+.0f} dB)']
        if 'suppression_strength' in kv:
            bits.append(f"supp {float(kv['suppression_strength']):.2f}")
        if 'masking_depth' in kv and float(kv['masking_depth']):
            bits.append(f"mask {float(kv['masking_depth']):.2f}")
        if 'smoothing_mode' in kv and float(kv['smoothing_mode']):
            bits.append('NLM2D')
        if 'whitening_factor' in kv and float(kv['whitening_factor']):
            bits.append(f"whiten {float(kv['whitening_factor']):.2f}")
        if 'aggressiveness' in kv and float(kv['aggressiveness']):
            bits.append(f"aggr {float(kv['aggressiveness']):+.1f}")
        return 'specbleach ' + ', '.join(bits)
    if c == 'dpdfnet8':
        return 'DPDFNet-8'
    return _orig_label(c)


F.label = label


def main():
    b5 = F.load(['specbleach_confirm_beam5'])
    b1 = F.load(['specbleach_confirm_beam1'])
    noise_path = R / 'specbleach_noise_only' / 'noise_only.csv'
    lat_path = Path(__file__).resolve().parent / 'latency.txt'

    conds = [c for c in sorted({r['condition'] for r in b5})
             if c in ('unprocessed', 'dpdfnet2', 'dpdfnet8') or c.startswith('specbleach')]
    snrs = sorted({r['snr_db'] for r in b5})

    lines = ['# libspecbleach 0.4.1 vs DPDFNet — speaker-disjoint confirmation', '',
             'Generated from the result CSVs by `report_specbleach.py`; every cell is',
             'matched across the compared conditions (same clip, SNR, noise seed).', '']

    sub, keys = F.matched(b5, conds)
    lines += F.table_md(sub, conds, [s for s in snrs if F.pooled(sub, conds[0], s)],
                        f'Confirmation, beam=5 ({len(keys)} matched cells)') + ['']

    lines += ['### Trimmed evaluation: 8 samples per bucket, worst sample dropped', '',
              'Each bucket is 2 clips x 4 noise seeds = 8 samples; the single worst sample',
              '(highest sample WER) is discarded and the remaining 7 are pooled.', '',
              '| Condition | ' + ' | '.join(f'{s:+.1f} dB' for s in snrs) + ' |',
              '|---|' + '---|' * len(snrs)]
    for c in conds:
        cells = []
        for s in snrs:
            t = trimmed_pooled(sub, c, s)
            cells.append(f"{t['wer']:.2f} ({t['kept']}/{t['n_samples']})" if t else '–')
        lines.append(f'| {label(c)} | ' + ' | '.join(cells) + ' |')
    lines.append('')

    if b1:
        sub1, keys1 = F.matched(b1, conds)
        lines += F.table_md(sub1, conds, [s for s in sorted({r['snr_db'] for r in sub1})
                                          if F.pooled(sub1, conds[0], s)],
                            f'Confirmation, beam=1 confirmatory ({len(keys1)} matched cells)') + ['']

    lines += ['### Paired differences vs DPDFNet-8 (beam=5)', '',
              '| Comparison | SNR | ΔWER (pp) | 95% CI | method |', '|---|---|---|---|---|']
    for c in conds:
        if c == 'dpdfnet8':
            continue
        for s in snrs:
            r = F.bootstrap(b5, c, 'dpdfnet8', s)
            if r:
                lines.append(f"| {label(c)} | {s:+.1f} | {r['d']:+.2f} | "
                             f"[{r['lo']:+.2f}, {r['hi']:+.2f}] | {r['method']} |")
    lines.append('')

    lines += ['### Decision gate', '',
              'Band = 0 ± 2.5 dB. Requirement: positive gain vs DPDF at every band SNR,',
              'no >2 pp regression at any SNR, stable low-SNR insertions.', '',
              'Gate uses the trimmed (8 samples, worst dropped) pooled WER.', '',
              '| Candidate | band gains (pp) | max regression (pp) | low-SNR stable | verdict |',
              '|---|---|---|---|---|']
    for c in [x for x in conds if x not in ('unprocessed', 'dpdfnet2', 'dpdfnet8')]:
        subc, _ = F.matched(b5, ['dpdfnet8', c])
        cs = sorted({r['snr_db'] for r in subc})
        def tw(cond, snr):
            t = trimmed_pooled(subc, cond, snr)
            return t['wer'] if t else None
        gains = [tw('dpdfnet8', s) - tw(c, s) for s in cs if abs(s) <= 2.5
                 and tw(c, s) is not None and tw('dpdfnet8', s) is not None]
        regs = [tw(c, s) - tw('dpdfnet8', s) for s in cs
                if tw(c, s) is not None and tw('dpdfnet8', s) is not None]
        ins_ok = all(tw(c, s) < 100 for s in cs if s <= -5 and tw(c, s) is not None)
        verdict = bool(gains) and min(gains) > 0 and max(regs, default=0) <= 2.0 and ins_ok
        lines.append(f"| {label(c)} | {', '.join(f'{g:+.2f}' for g in gains) or 'n/a'} | "
                     f"{max(regs, default=0):+.2f} | {'yes' if ins_ok else 'no'} | "
                     f"{'QUALIFIES' if verdict else 'does not qualify'} |")
    lines.append('')

    if noise_path.exists():
        import statistics as st
        nrows = list(csv.DictReader(open(noise_path)))
        lines += ['### Noise-only attenuation', '', '| Condition | attenuation (dB) | burst ratio |',
                  '|---|---|---|']
        for c in sorted({r['condition'] for r in nrows}):
            sel = [r for r in nrows if r['condition'] == c]
            lines.append(f"| {label(c)} | {st.mean(float(r['noise_att_db']) for r in sel):+.2f} | "
                         f"{st.mean(float(r['burst_ratio']) for r in sel):.2f} |")
        lines.append('')

    if lat_path.exists():
        lines += ['### Latency and throughput (this host)', '```'] + \
                 lat_path.read_text().strip().splitlines() + ['```', '']

    frozen = Path(__file__).resolve().parent / 'frozen_configs.json'
    if frozen.exists():
        lines += ['### Frozen configurations', '', '```json',
                  json.dumps(json.loads(frozen.read_text()), indent=2), '```', '']

    OUT.write_text('\n'.join(lines))
    print('\n'.join(lines[:40]))
    print(f'\nwrote {OUT}')


if __name__ == '__main__':
    main()
