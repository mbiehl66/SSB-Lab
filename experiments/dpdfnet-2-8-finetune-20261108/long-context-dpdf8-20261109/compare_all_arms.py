#!/usr/bin/env python3
"""One fixed 40-condition paired WRR monitor for stock, step1 and three ablations."""
import argparse,json
from pathlib import Path
from monitor_generalization import load, select_stock_worst, remove_fixed_worst, scored, evaluate

LABELS=('stock','step1','step2_original_2s','step2_horizon_4s','step2_magnitude_loss')


def compare(paths,draws=3000):
    if set(paths)!=set(LABELS):raise ValueError('Require all five comparator models')
    data={label:load(paths[label]) for label in LABELS}
    base=data['stock']; dropped=select_stock_worst(base)
    out={}
    for label,rows in data.items():
        full=scored(rows)
        trim=scored(remove_fixed_worst(rows,dropped))
        record={'full_weighted_wrr':full['weighted_wrr'],'trimmed_weighted_wrr':trim['weighted_wrr'],
                'full_weighted_wer':full['weighted_wer'],'trimmed_weighted_wer':trim['weighted_wer'],
                'trimmed_by_snr_wrr':{str(z):v['wrr'] for z,v in trim['by_snr'].items()},
                'full_by_snr_wrr':{str(z):v['wrr'] for z,v in full['by_snr'].items()}}
        if label!='stock':
            check=evaluate(base,rows,draws=draws,dropped=dropped)
            record['change_vs_stock_trimmed_wrr_pp']=check['primary_trimmed']['paired_deltas']['weighted_wrr']
            record['speaker_bootstrap_95pct_CI']=check['primary_trimmed']['speaker_bootstrap_95pct_CIs'].get('weighted_wrr')
            record['gate']=check['gate']
        out[label]=record
    for label in LABELS[2:]:
        out[label]['change_vs_step1_trimmed_wrr_pp']=out[label]['trimmed_weighted_wrr']-out['step1']['trimmed_weighted_wrr']
    return {'selection_metric':'WRR only, 5/35/35/20/5 weights at -10/-5/0/+5/+10 dB',
            'trim':'Worst STOCK case at each SNR excluded from ALL models, untrimmed results preserved',
            'fixed_trim_cases':{str(s):v for s,v in dropped.items()},
            'n_full':40,'n_trimmed':35,'n_validation_speakers':8,
            'models':out,
            'methodological_limitation':'Repeated validation on same 8 speakers is exploratory; preserve untouched independent test for final confirmation'}


def main():
    p=argparse.ArgumentParser()
    for k in LABELS:p.add_argument('--'+k,required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--draws',default=3000,type=int)
    a=p.parse_args()
    result=compare({k:getattr(a,k) for k in LABELS},draws=a.draws)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    for k,r in result['models'].items():print(f'{k:26s} full={r["full_weighted_wrr"]:.3f}% trimmed={r["trimmed_weighted_wrr"]:.3f}%')

if __name__=='__main__':main()