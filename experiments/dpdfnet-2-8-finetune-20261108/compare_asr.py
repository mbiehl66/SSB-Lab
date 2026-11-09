#!/usr/bin/env python3
"""Strictly paired, speaker-cluster ASR comparisons for DPDFNet research.

No per-model worst-sample trimming, because it breaks paired comparisons.
Bootstrapped intervals are descriptive for the eight disjoint test speakers.
"""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
from suppression_policy import SNR_WEIGHTS, ceiling_db

METRICS = ('N', 'S', 'D', 'I')


def load(path):
    with Path(path).open(newline='') as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f'Empty or missing CSV: {path}')
    out = {}
    for r in rows:
        key = (r['name'], r['speaker'], int(r['snr_db']))
        if key in out:
            raise ValueError(f'Duplicate ASR record: {key}')
        out[key] = {k: int(r[k]) for k in METRICS} | {'ref': r['ref']}
    return out


def pooled(data, selected):
    d = {m: sum(data[k][m] for k in selected) for m in METRICS}
    if d['N'] <= 0:
        raise ValueError('No reference words')
    return {'N': d['N'], 'S': d['S'], 'D': d['D'], 'I': d['I'],
            'WER_pct': 100*(d['S']+d['D']+d['I'])/d['N'],
            'WRR_pct': 100*(d['N']-d['S']-d['D'])/d['N']}


def compare(name_to_path, seed=20261108, draws=5000):
    records = {k: load(p) for k,p in name_to_path.items()}
    keys = set(next(iter(records.values())))
    for name, data in records.items():
        if set(data) != keys:
            raise ValueError(f'Unpaired conditions for {name}: missing={len(keys-set(data))}, extras={len(set(data)-keys)}')
    for k in keys:
        if len({records[m][k]['ref'] for m in records}) != 1:
            raise ValueError(f'Reference mismatch for {k}')
        if len({records[m][k]['N'] for m in records}) != 1:
            raise ValueError(f'Reference length mismatch for {k}')
    required = {'raw','stock_dpdf2','stock_dpdf8','enhanced_dpdf2','enhanced_dpdf8'}
    if not required <= set(records):
        raise ValueError(f'Missing required comparisons: {sorted(required-set(records))}')
    rng = np.random.default_rng(seed)
    summary, deltas = [], []
    for snr in sorted({k[2] for k in keys}):
        snrkeys = sorted(k for k in keys if k[2] == snr)
        speakers = sorted({k[1] for k in snrkeys})
        for name,data in records.items():
            summary.append({'snr_db': snr,'method': name,'speakers': len(speakers), 'ceiling_db': None if name=='raw' else ceiling_db(snr), **pooled(data,snrkeys)})
        for model,stock in (('enhanced_dpdf2','stock_dpdf2'),('enhanced_dpdf8','stock_dpdf8')):
            trained, original = records[model], records[stock]
            d = pooled(trained,snrkeys)['WER_pct']-pooled(original,snrkeys)['WER_pct']
            r = pooled(trained,snrkeys)['WRR_pct']-pooled(original,snrkeys)['WRR_pct']
            # Resample speaker IDs, not individual 10-ms frames / SNR conditions.
            dr=[]; dd=[]
            by_speaker = {s: [k for k in snrkeys if k[1]==s] for s in speakers}
            for _ in range(draws):
                sample = [k for s in rng.choice(speakers,len(speakers),replace=True) for k in by_speaker[s]]
                dr.append(pooled(trained,sample)['WRR_pct']-pooled(original,sample)['WRR_pct'])
                dd.append(pooled(trained,sample)['WER_pct']-pooled(original,sample)['WER_pct'])
            deltas.append({'snr_db':snr,'comparison': f'{model} minus {stock}',
                          'delta_WER_pp': d, 'delta_WRR_pp': r,
                          'WER_CI_2.5_pp':float(np.quantile(dd,.025)), 'WER_CI_97.5_pp':float(np.quantile(dd,.975)),
                          'WRR_CI_2.5_pp':float(np.quantile(dr,.025)), 'WRR_CI_97.5_pp':float(np.quantile(dr,.975)),
                          'speakers':len(speakers)})
    return summary,deltas


def save_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader();writer.writerows(rows)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=Path('results'))
    p.add_argument('--output',type=Path,default=Path('results/comparison'))
    p.add_argument('--draws',type=int,default=5000)
    a=p.parse_args()
    labels=('raw','stock_dpdf2','stock_dpdf8','enhanced_dpdf2','enhanced_dpdf8')
    manifest={label:a.root / f'asr_{label}' / 'per_clip.csv' for label in labels}
    summary,deltas=compare(manifest,draws=a.draws)
    save_csv(a.output/'pooled_by_snr.csv',summary)
    save_csv(a.output/'paired_delta_bootstrap.csv',deltas)
    weighted=[]
    for method in labels:
        bucket={int(r['snr_db']):r for r in summary if r['method']==method}
        if set(bucket)!=set(SNR_WEIGHTS):
            raise ValueError(f'Incomplete SNR coverage for {method}')
        weighted.append({'method':method,
                         'weighted_WRR_pct':sum(SNR_WEIGHTS[s]*bucket[s]['WRR_pct'] for s in SNR_WEIGHTS),
                         'weighted_WER_pct':sum(SNR_WEIGHTS[s]*bucket[s]['WER_pct'] for s in SNR_WEIGHTS),
                         'N_total':sum(bucket[s]['N'] for s in SNR_WEIGHTS),
                         'S_total':sum(bucket[s]['S'] for s in SNR_WEIGHTS),
                         'D_total':sum(bucket[s]['D'] for s in SNR_WEIGHTS),
                         'I_total':sum(bucket[s]['I'] for s in SNR_WEIGHTS),
                         'policy':'post-model floor frozen by known test SNR; not adaptive SNR estimation'})
    save_csv(a.output/'weighted_WRR_summary.csv',weighted)
    print(json.dumps({'methods':len(labels),'SNRs':sorted({x['snr_db'] for x in summary}),
                      'speaker_clusters_per_snr':sorted({x['speakers'] for x in summary}),
                      'note':'All 8 speakers included; exploratory bootstrap intervals; original transcripts retained.'},indent=2))


if __name__=='__main__': main()