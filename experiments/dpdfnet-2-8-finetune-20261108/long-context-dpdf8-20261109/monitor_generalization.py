#!/usr/bin/env python3
"""Paired WRR-first DPDFNet-8 checkpoint monitor, with fixed 1-of-8 SNR trimming.

The lowest-WRR *stock* recording per SNR is excluded from BOTH stock and all
candidates. This is a prespecified, baseline-only, fixed paired trim: a candidate
cannot select which of its own failures to hide. Report untrimmed results too.
WER and ASR insertions remain diagnostics, not checkpoint rejection criteria.
The independent test-clean speakers must never be used here.
"""
import argparse
import json
from pathlib import Path
import numpy as np

SNRS = (-10, -5, 0, 5, 10)
WEIGHTS = {-10: 0.05, -5: 0.35, 0: 0.35, 5: 0.20, 10: 0.05}
KEYS = ('N', 'S', 'D', 'I')


def load(directory, require_full=True):
    directory = Path(directory)
    obs = directory / 'observations'
    rows = {}
    for p in sorted(obs.glob('*.json')):
        r = json.loads(p.read_text())
        key = (str(r['speaker']), int(r['snr_db']))
        if key in rows:
            raise ValueError(f'Duplicate {key}')
        if not (set(KEYS) | {'reference'} <= r.keys()):
            raise ValueError(f'Invalid {p}')
        rows[key] = r
    if not rows:
        raise ValueError(f'No ASR observations in {obs}')
    if require_full:
        validate_full(rows)
    return rows


def validate_full(rows):
    speakers = {sp for sp, _ in rows}
    if len(speakers) != 8 or len(rows) != 40 or any(
        {sp for sp, z in rows if z == snr} != speakers for snr in SNRS
    ):
        raise ValueError(f'Incomplete validation: {len(rows)} rows; expected same 8 speakers at all five SNRs')
    for k, r in rows.items():
        if int(r['N']) <= 0 or any(int(r[x]) < 0 for x in KEYS) or int(r['S']) + int(r['D']) > int(r['N']):
            raise ValueError(f'Invalid ASR alignment at {k}')


def scored(rows):
    out = {}
    weighted = {'weighted_wrr': 0., 'weighted_wer': 0., 'weighted_insertions_per_100': 0.}
    for snr in SNRS:
        clips = [r for (_, z), r in rows.items() if z == snr]
        if not clips:
            raise ValueError(f'No retained observations at {snr} dB')
        d = {k: sum(int(r[k]) for r in clips) for k in KEYS}
        if d['N'] <= 0:
            raise ValueError(f'No reference words at {snr} dB')
        d.update(clips=len(clips), wrr=100 * (d['N'] - d['S'] - d['D']) / d['N'],
                 wer=100 * (d['S'] + d['D'] + d['I']) / d['N'],
                 insertion_per_100=100 * d['I'] / d['N'])
        out[snr] = d
        weighted['weighted_wrr'] += WEIGHTS[snr] * d['wrr']
        weighted['weighted_wer'] += WEIGHTS[snr] * d['wer']
        weighted['weighted_insertions_per_100'] += WEIGHTS[snr] * d['insertion_per_100']
    return {'by_snr': out, **weighted}


def select_stock_worst(base):
    """Freeze exactly one exclusion per bucket from unchanged stock WRR only."""
    validate_full(base)
    dropped = {}
    for snr in SNRS:
        cases = [(sp, r) for (sp, z), r in base.items() if z == snr]
        # Select lowest WRR; deterministic speaker-ID tie-break. Never use candidate outcome.
        sp, r = min(cases, key=lambda sr: ((int(sr[1]['N']) - int(sr[1]['S']) - int(sr[1]['D'])) / int(sr[1]['N']), str(sr[0])))
        dropped[snr] = {'speaker': str(sp), 'snr_db': snr, 'stock_Wrr_pct':
                        100 * (int(r['N']) - int(r['S']) - int(r['D'])) / int(r['N']),
                        'reference_words': int(r['N'])}
    return dropped


def remove_fixed_worst(rows, dropped):
    forbidden = {(v['speaker'], int(z)) for z, v in dropped.items()}
    result = {k: v for k, v in rows.items() if k not in forbidden}
    if len(result) != len(rows) - len(SNRS) or any(
        sum(1 for _, z in result if z == snr) != 7 for snr in SNRS
    ):
        raise ValueError('Trimming must exclude exactly one of eight paired clips per SNR')
    return result


def _differences(b, c):
    return {key: c[key] - b[key] for key in
            ('weighted_wrr', 'weighted_wer', 'weighted_insertions_per_100')}


def evaluate(base, candidate, draws=3000, seed=20261109, dropped=None):
    validate_full(base)
    validate_full(candidate)
    if set(base) != set(candidate):
        raise ValueError('Unpaired clips; refusing comparison')
    for k in base:
        if base[k]['reference'] != candidate[k]['reference'] or int(base[k]['N']) != int(candidate[k]['N']):
            raise ValueError(f'Changed reference for {k}')
    if dropped is None:
        dropped = select_stock_worst(base)
    else:
        expected = select_stock_worst(base)
        if dropped != expected:
            raise ValueError('Frozen exclusions do not match stock-only selection')
    baseline_all, candidate_all = scored(base), scored(candidate)
    # Optional second dimension for the new balanced validation cohort.
    # Use UNTRIMMED paired cases to avoid unequal family weights after exclusion.
    family_effects={}
    if all(base[k].get('noise_family') is not None for k in base):
        if any(base[k].get('noise_family')!=candidate[k].get('noise_family') for k in base):
            raise ValueError('Noise-family mismatch across paired checkpoint observations')
        for z in SNRS:
            for family in sorted({base[k]['noise_family'] for k in base if k[1]==z}):
                keys=[k for k in sorted(base) if k[1]==z and base[k]['noise_family']==family]
                bb={k:base[k] for k in keys};cc={k:candidate[k] for k in keys}
                n=sum(int(bb[k]['N']) for k in keys)
                if not n:raise ValueError('Empty noise-family reference')
                bw=100*sum(int(bb[k]['N'])-int(bb[k]['S'])-int(bb[k]['D']) for k in keys)/n
                cw=100*sum(int(cc[k]['N'])-int(cc[k]['S'])-int(cc[k]['D']) for k in keys)/n
                family_effects[f'{z}:{family}']={'clips':len(keys),'reference_words':n,
                    'stock_WRR_pct':bw,'candidate_WRR_pct':cw,'delta_WRR_pp':cw-bw}
    b0 = remove_fixed_worst(base, dropped)
    c0 = remove_fixed_worst(candidate, dropped)
    b, c = scored(b0), scored(c0)
    delta = _differences(b, c)
    speakers = sorted({s for s, _ in base})
    rng = np.random.default_rng(seed)
    metric = []
    for _ in range(draws):
        sampled = rng.choice(speakers, len(speakers), replace=True)
        bs, cs = {}, {}
        for i, speaker in enumerate(sampled):
            for snr in SNRS:
                key = (str(speaker), snr)
                if key in b0:
                    bs[(f'{i}_{speaker}', snr)] = b0[key]
                    cs[(f'{i}_{speaker}', snr)] = c0[key]
        # On the rare draw where all resampled speakers were excluded at one SNR,
        # resample again rather than silently renormalizing SNR weights.
        if any(not any(z == snr for _, z in bs) for snr in SNRS):
            continue
        metric.append(list(_differences(scored(bs), scored(cs)).values()))
    if draws and not metric:
        raise ValueError('Insufficient bootstrap draws after fixed paired exclusions')
    ci = {}
    if metric:
        mat = np.array(metric)
        ci = {key: [round(float(x), 3) for x in np.quantile(mat[:, i], [.025, .975])]
              for i, key in enumerate(delta)}
    by_snr = {str(s): {key: round(c['by_snr'][s][key] - b['by_snr'][s][key], 3)
                       for key in ('wrr', 'wer', 'insertion_per_100')} for s in SNRS}
    # WRR alone determines advancement, with a narrow WRR-only safeguard against
    # collapsing performance in the critical -5 / 0 dB conditions.
    core_ok = all(by_snr[str(s)]['wrr'] >= -5.0 for s in (-5, 0))
    eligible = delta['weighted_wrr'] > 0 and core_ok
    return {
        'primary_metric': 'five-SNR weighted word recognition rate (WRR), 1-of-8 stock-baseline-trimmed per SNR',
        'trim_rule': 'For each SNR remove the lowest-WRR stock-model clip (ties: speaker ID) from BOTH stock and candidate; frozen across all checkpoints.',
        'n_speakers': len(speakers), 'n_conditions_full': len(base),
        'n_conditions_primary': len(b0), 'conditions_per_snr_primary': 7,
        'dropped_stock_worst': {str(k): v for k, v in dropped.items()},
        'primary_trimmed': {'baseline': b, 'candidate': c, 'paired_deltas': delta,
                            'by_snr_delta': by_snr, 'speaker_bootstrap_95pct_CIs': ci,
                            'bootstrap_draws_valid': len(metric)},
        'by_noise_family_snr_untrimmed':family_effects,
        'full_untrimmed': {'baseline': baseline_all, 'candidate': candidate_all,
                           'paired_deltas': _differences(baseline_all, candidate_all)},
        'gate': 'eligible_for_further_independent_confirmation' if eligible else 'do_not_advance_on_wrr',
        'gate_basis': 'Trimmed weighted WRR positive, with neither -5 nor 0 dB trimmed WRR lower by >5 points; no WER/insertion veto.',
        'limitations': ('WRR excludes insertion penalties, but ASR alignment can still be affected by insertions. '
                        'Removing one of eight clips raises observed mean WRR and reduces validation size; '
                        'report all eight alongside the trimmed seven. Repeated checkpoint selection on '
                        'the same validation speakers can itself overfit. The untouched test corpus and '
                        'paired listening tests remain necessary before deployment.')}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--stock', type=Path, required=True)
    p.add_argument('--candidate', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--draws', type=int, default=3000)
    a = p.parse_args()
    report = evaluate(load(a.stock), load(a.candidate), draws=a.draws)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=2))
    d = report['primary_trimmed']['paired_deltas']
    raw = report['full_untrimmed']['paired_deltas']
    print(f"gate={report['gate']} trimmed ΔWRR={d['weighted_wrr']:+.2f}pp "
          f"(untrimmed {raw['weighted_wrr']:+.2f}pp); "
          f"diagnostic trimmed ΔWER={d['weighted_wer']:+.2f}pp "
          f"ΔI/100={d['weighted_insertions_per_100']:+.2f}")

if __name__ == '__main__':
    main()