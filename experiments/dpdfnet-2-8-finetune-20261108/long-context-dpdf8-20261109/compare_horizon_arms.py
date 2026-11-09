#!/usr/bin/env python3
"""Compare the same 40 speaker-disjoint recordings across DPDFNet-8 horizon arms.

The frozen stock-defined lowest-WRR case for each SNR is removed from ALL
variants, retaining a paired 7-clip-per-SNR primary and untrimmed 8-clip check.
"""
import argparse,json
from pathlib import Path
from monitor_generalization import load,evaluate,scored,remove_fixed_worst,select_stock_worst


def report(stock,reference,short,extended,draws=3000):
    src={k:load(p) for k,p in {'stock':stock,'step1':reference,'step2_original_2s':short,'step2_extended_4s':extended}.items()}
    dropped=select_stock_worst(src['stock'])
    results={key:evaluate(src['stock'],cases,draws=draws,dropped=dropped) for key,cases in src.items() if key!='stock'}
    # Step1 is the accepted experimental comparator, not just stock.
    # evaluate() anchors its frozen exclusion to the baseline model; for
    # comparing experimental checkpoints, compute both on the STOCK exclusion.
    a=remove_fixed_worst(src['step1'],dropped)
    b=remove_fixed_worst(src['step2_extended_4s'],dropped)
    c=remove_fixed_worst(src['step2_original_2s'],dropped)
    metrics={key:scored(remove_fixed_worst(cases,dropped)) for key,cases in src.items()}
    full={key:scored(cases) for key,cases in src.items()}
    return {'frozen_trim_stock_cases':{str(k):v for k,v in dropped.items()},
            'paired_snr':{str(s):{key:metrics[key]['by_snr'][s]['wrr'] for key in metrics} for s in (-10,-5,0,5,10)},
            'weighted_primary_wrr':{key:metrics[key]['weighted_wrr'] for key in metrics},
            'weighted_full_wrr':{key:full[key]['weighted_wrr'] for key in metrics},
            'extended_vs_step1_trimmed_wrr_pp':metrics['step2_extended_4s']['weighted_wrr']-metrics['step1']['weighted_wrr'],
            'extended_vs_original_step2_trimmed_wrr_pp':metrics['step2_extended_4s']['weighted_wrr']-metrics['step2_original_2s']['weighted_wrr'],
            'candidate_reports':{k:v for k,v in results.items() if v is not None},
            'note':'WRR-only selection, per-SNR paired fixed stock exclusion; all full scores retained; validation not final test'}


def main():
    p=argparse.ArgumentParser()
    for k in ('stock','step1','short','extended'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--draws',type=int,default=3000)
    a=p.parse_args()
    result=report(a.stock,a.step1,a.short,a.extended,draws=a.draws)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'trimmed_wrr':result['weighted_primary_wrr'],
                      'delta_extended_vs_step1_pp':result['extended_vs_step1_trimmed_wrr_pp'],
                      'delta_extended_vs_2s_step2_pp':result['extended_vs_original_step2_trimmed_wrr_pp']},indent=2))

if __name__=='__main__':main()