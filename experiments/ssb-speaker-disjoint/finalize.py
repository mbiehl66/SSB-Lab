"""Final analysis: matched tables, deltas, cluster bootstrap, gate, REPORT.md.

Matching: a cell (clip, SNR, seed) enters a comparison only if every compared
condition has that cell, so no condition gets credit from a different seed set.
"""
import csv, json, sys
from pathlib import Path
import numpy as np

LAB = Path(__file__).resolve().parent.parent.parent
R = LAB / 'work/gaussian_eval/ssb_disjoint_results'


def load(dirs):
    rows = []
    for d in dirs:
        base = R / d
        files = ([base / 'observations.csv'] if (base / 'observations.csv').exists()
                 else sorted(base.glob('*.csv')))
        for f in files:
            rows += list(csv.DictReader(open(f)))
    for r in rows:
        for k in ('S', 'D', 'I', 'reference_words', 'snr_db', 'WER_pct'):
            r[k] = float(r[k])
        r['noise_seed'] = int(float(r['noise_seed']))
        r['first_word_hit'] = int(float(r.get('first_word_hit', 0)))
    return rows


def matched(rows, conds, snrs=None):
    sub = [r for r in rows if r['condition'] in conds and (snrs is None or r['snr_db'] in snrs)]
    by = {}
    for r in sub:
        by.setdefault((r['clip_id'], r['snr_db'], r['noise_seed']), {})[r['condition']] = r
    keys = [k for k, v in by.items() if set(conds) <= set(v)]
    return [by[k][c] for k in keys for c in conds], keys


def pooled(sub, cond, snr):
    sel = [r for r in sub if r['condition'] == cond and r['snr_db'] == snr]
    if not sel:
        return None
    S = sum(r['S'] for r in sel); D = sum(r['D'] for r in sel); I = sum(r['I'] for r in sel)
    N = sum(r['reference_words'] for r in sel)
    return {'wer': 100 * (S + D + I) / max(N, 1), 'S': S, 'D': D, 'I': I, 'N': N,
            'n': len(sel), 'fw': sum(r['first_word_hit'] for r in sel) / max(len(sel), 1)}


def label(c):
    if c == 'unprocessed':
        return 'Raw'
    if c == 'dpdfnet2':
        return 'DPDFNet-2'
    if c == 'wdsp_standard':
        return 'WDSP Std stock'
    if c == 'wdsp_premium':
        return 'WDSP Premium'
    d = {}
    for part in c.split(':', 1)[1].split(','):
        k, _, v = part.partition('=')
        d[k.strip()] = float(v)
    return f"WDSP Std floor {d.get('mask_floor_db', -20):+.0f} dB"


def bootstrap(sub, cond, ref, snr, n_boot=4000, seed=7):
    rng = np.random.default_rng(seed)
    keys = {}
    for r in sub:
        if r['snr_db'] == snr and r['condition'] in (cond, ref):
            keys.setdefault((r['speaker_id'], r['clip_id'], r['noise_seed']), {})[r['condition']] = r
    keys = {k: v for k, v in keys.items() if {cond, ref} <= set(v)}
    if not keys:
        return None
    spk = sorted({k[0] for k in keys})
    by = {s: [k for k in keys if k[0] == s] for s in spk}

    def diff(sel):
        e = n = 0
        for k in sel:
            a, b = keys[k][cond], keys[k][ref]
            e += (a['S'] + a['D'] + a['I']) - (b['S'] + b['D'] + b['I'])
            n += a['reference_words']
        return 100 * e / max(n, 1)

    point = diff(list(keys))
    if len(spk) < 6:
        # Pre-decided fallback for few speakers: paired per-cell differences, t interval.
        diffs = []
        for k in keys:
            a, b = keys[k][cond], keys[k][ref]
            n = a['reference_words']
            diffs.append(100 * ((a['S'] + a['D'] + a['I']) - (b['S'] + b['D'] + b['I'])) / n)
        diffs = np.array(diffs)
        se = diffs.std(ddof=1) / np.sqrt(len(diffs)) if len(diffs) > 1 else 0.0
        return {'d': point, 'lo': float(diffs.mean() - 2.045 * se),
                'hi': float(diffs.mean() + 2.045 * se),
                'spk': len(spk), 'method': f'paired t (n={len(diffs)} cells)'}
    boots = []
    for _ in range(n_boot):
        sel = [k for s in rng.choice(spk, size=len(spk), replace=True) for k in by[s]]
        boots.append(diff(sel))
    boots = np.array(boots)
    return {'d': point, 'lo': float(np.percentile(boots, 2.5)), 'hi': float(np.percentile(boots, 97.5)),
            'spk': len(spk), 'method': 'speaker-cluster bootstrap'}


def table_md(sub, conds, snrs, title):
    out = [f'### {title}', '', '| Condition | ' + ' | '.join(f'{s:+.1f} dB' for s in snrs) + ' |',
           '|---|' + '---|' * len(snrs)]
    for c in conds:
        cells = []
        for s in snrs:
            p = pooled(sub, c, s)
            cells.append(f'{p["wer"]:.2f}' if p else '–')
        out.append(f'| {label(c)} | ' + ' | '.join(cells) + ' |')
    out += ['', '| Condition | S | D | I | WER | first-word | clips>50 ins |',
            '|---|---|---|---|---|---|---|']
    for c in conds:
        sel = [r for r in sub if r['condition'] == c]
        S = sum(r['S'] for r in sel); D = sum(r['D'] for r in sel); I = sum(r['I'] for r in sel)
        N = sum(r['reference_words'] for r in sel)
        fw = sum(r['first_word_hit'] for r in sel) / max(len(sel), 1)
        ins = sum(1 for r in sel if r['I'] > 50)
        out.append(f'| {label(c)} | {S:.0f} | {D:.0f} | {I:.0f} | {100*(S+D+I)/max(N,1):.2f} | {fw:.2f} | {ins} |')
    return out


def main():
    b5 = load(['confirm_beam5'])
    b1 = load(['confirm_beam1'])
    dev = load(['dev_guardrail_beam5'])
    cfg = json.loads((R / 'protocol/frozen_configs.json').read_text())
    lat = (R / 'latency.txt').read_text().strip().splitlines()
    noise = list(csv.DictReader(open(R / 'noise_only/noise_only.csv')))

    core5 = ['unprocessed', 'dpdfnet2', 'wdsp_standard']
    band = [0.0, -5.0, 5.0]
    tun = ['dpdfnet2', 'wdsp_standard'] + cfg['chosen']

    lines = ['# SSB speaker-disjoint WDSP optimisation and confirmation', '',
             'Generated by `finalize.py` from the result CSVs; every cell is matched',
             'across the compared conditions (same clip, SNR and noise seed).', '']

    snrs5 = sorted({r['snr_db'] for r in b5})
    sub5, keys5 = matched(b5, core5)
    lines += table_md(sub5, core5, [s for s in snrs5 if pooled(sub5, core5[0], s)], 
                      f'Confirmation, beam=5, core conditions ({len(keys5)} matched cells)') + ['']

    subt, keyst = matched(b5, tun, band)
    lines += table_md(subt, tun, band, f'Confirmation, beam=5, tuned candidates '
                      f'({len(keyst)} matched cells, band SNRs)') + ['']

    sub1, keys1 = matched(b1, core5)
    if sub1:
        lines += table_md(sub1, core5, [s for s in sorted({r['snr_db'] for r in sub1})
                                        if pooled(sub1, core5[0], s)],
                          f'Confirmation, beam=1 confirmatory ({len(keys1)} matched cells)') + ['']

    lines += ['### Paired differences vs DPDFNet-2 (beam=5)', '',
              '| Comparison | SNR | ΔWER (pp) | 95% CI | method |', '|---|---|---|---|---|']
    for c in [x for x in (core5 + cfg['chosen'] + ['wdsp_premium']) if x != 'dpdfnet2']:
        for s in snrs5:
            r = bootstrap(b5, c, 'dpdfnet2', s)
            if r:
                lines.append(f"| {label(c)} | {s:+.1f} | {r['d']:+.2f} | "
                             f"[{r['lo']:+.2f}, {r['hi']:+.2f}] | {r['method']} |")
    lines.append('')

    lines += ['### Decision gate', '',
              'Band = 0 ± 2.5 dB. Requirement: positive gain vs DPDF at every band SNR,',
              'no >2 pp regression at any SNR, stable low-SNR insertions.']
    lines.append('')
    lines += ['| Candidate | band gains (pp) | max regression (pp) | low-SNR stable | verdict |',
              '|---|---|---|---|---|']
    for c in cfg['chosen'] + ['wdsp_standard', 'wdsp_premium']:
        subc, _ = matched(b5, ['dpdfnet2', c])
        c_snrs = sorted({r['snr_db'] for r in subc})
        gains = []
        for s in [x for x in c_snrs if abs(x) <= 2.5]:
            a, b = pooled(subc, c, s), pooled(subc, 'dpdfnet2', s)
            if a and b:
                gains.append(b['wer'] - a['wer'])
        regs = [pooled(subc, c, s)['wer'] - pooled(subc, 'dpdfnet2', s)['wer']
                for s in c_snrs
                if pooled(subc, c, s) and pooled(subc, 'dpdfnet2', s)]
        ins_ok = all((pooled(subc, c, s)['wer'] < 100) for s in c_snrs
                     if s <= -5 and pooled(subc, c, s))
        verdict = (bool(gains) and min(gains) > 0 and max(regs, default=0) <= 2.0 and ins_ok)
        lines.append(f"| {label(c)} | {', '.join(f'{g:+.2f}' for g in gains) or 'n/a'} | "
                     f"{max(regs, default=0):+.2f} | {'yes' if ins_ok else 'no'} | "
                     f"{'QUALIFIES' if verdict else 'does not qualify'} |")
    lines.append('')

    lines += ['### Noise-only attenuation (speech-free Gaussian noise)', '',
              '| Condition | attenuation (dB) | burst ratio |', '|---|---|---|']
    import statistics as st
    for c in sorted({r['condition'] for r in noise}):
        sel = [r for r in noise if r['condition'] == c]
        lines.append(f"| {label(c)} | {st.mean(float(r['noise_att_db']) for r in sel):+.2f} | "
                     f"{st.mean(float(r['burst_ratio']) for r in sel):.2f} |")
    lines.append('')

    if dev:
        devc = [c for c in ['unprocessed', 'dpdfnet2', 'wdsp_standard'] if any(r['condition'] == c for r in dev)]
        if len(devc) > 1:
            subd, keyd = matched(dev, devc)
            lines += table_md(subd, devc, sorted({r['snr_db'] for r in subd}),
                              f'Development guardrails, beam=5 ({len(keyd)} matched cells)') + ['']
        devt = [c for c in ['dpdfnet2', 'wdsp_standard'] + cfg['chosen']
                if any(r['condition'] == c for r in dev)]
        if len(devt) > 2:
            subt2, keyt2 = matched(dev, devt)
            lines += table_md(subt2, devt, sorted({r['snr_db'] for r in subt2}),
                              f'Development guardrails, frozen candidates '
                              f'({len(keyt2)} matched cells)') + ['']

    lines += ['### Latency and throughput (this host)', '```'] + lat + ['```', '']
    lines += ['### Frozen configurations', '', '```json',
              json.dumps({k: cfg[k] for k in ('chosen', 'finding', 'note')}, indent=2), '```', '']
    (LAB / 'experiments/ssb-speaker-disjoint/REPORT.md').write_text('\n'.join(lines))
    print('\n'.join(lines[:60]))
    print(f'\nwrote {LAB/"experiments/ssb-speaker-disjoint/REPORT.md"}')


if __name__ == '__main__':
    main()
