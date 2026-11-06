#!/usr/bin/env python3
"""Frozen independent evaluation with paired speaker-cluster bootstrap.

All validation configs were determined before any held-out WER. SNR specific
frozen config is a 'candidate'; fixed direct20/25/30 are prespecified comparators.
"""
from pathlib import Path
import json,numpy as np,pandas as pd
from analyze import load,summary
ROOT=Path(__file__).resolve().parent

def pair(g,a,b,seed=123,boots=20000):
    idx=['speaker','noise_type']
    pv=g[g.path.isin([a,b])].pivot(index=idx,columns='path',values=['errors','reference_words'])
    if a not in pv.errors.columns or b not in pv.errors.columns:return None
    if not (pv['reference_words'][a]==pv['reference_words'][b]).all():raise AssertionError('Unmatched references')
    p=pv.groupby(level='speaker').sum()
    n=p['reference_words'][a].to_numpy(float)
    da=p['errors'][a].to_numpy(float);db=p['errors'][b].to_numpy(float)
    rng=np.random.default_rng(seed)
    ii=rng.integers(0,len(n),size=(boots,len(n)))
    delta=100*(db[ii].sum(axis=1)-da[ii].sum(axis=1))/n[ii].sum(axis=1)
    return (round(100*(db.sum()-da.sum())/n.sum(),3),round(float(np.quantile(delta,.025)),3),round(float(np.quantile(delta,.975)),3))

def main():
    df=load('validation');s=summary(df);s.to_csv(ROOT/'validation_summary.csv',index=False)
    selection=json.loads((ROOT/'frozen.json').read_text());rows=[];comparisons=[]
    for snr,g in df.groupby('snr_db'):
        cfg=selection[str(float(snr))]
        frozen=f'hybrid_{cfg["profile"]}_{cfg["cap"]}' if cfg['kind']=='hybrid' else f'direct_{cfg["cap"]}'
        reference_words=int(g[g.path=='raw'].reference_words.sum())
        row=dict(snr_db=snr,frozen=frozen,reference_words=reference_words,n_speakers=g.speaker.nunique(),n_noise_replicates=g.noise_type.nunique())
        for path,name in [('raw','raw'),('direct_15','direct15'),('direct_20','direct20'),('direct_25','direct25'),('direct_30','direct30'),('direct_35','direct35'),(frozen,'frozen'),('hybrid_mask5_spectral35_20','mask5_cf_dpdf20')]:
            q=g[g.path==path]
            if len(q)!=len(g[g.path=='raw']):continue
            row[name+'_wer']=round(100*q.errors.sum()/q.reference_words.sum(),3)
            row[name+'_atten']=round(q.noise_attenuation_db.mean(),3)
        rows.append(row)
        for family in ('white','colored','combined'):
            gf=g if family=='combined' else g[g.noise_type==family]
            for alternative in [frozen,'direct_25','direct_30','direct_35','hybrid_mask5_spectral35_20']:
                if alternative=='direct_20':continue
                p=pair(gf,'direct_20',alternative)
                if p is not None:
                    comparisons.append(dict(snr_db=snr,noise=family,path=alternative,reference='direct_20',delta_wer_pp=p[0],ci95_low=p[1],ci95_high=p[2],n_speakers=gf.speaker.nunique()))
    summary_table=pd.DataFrame(rows).sort_values('snr_db');summary_table.to_csv(ROOT/'holdout_comparison.csv',index=False)
    pairs=pd.DataFrame(comparisons);pairs.to_csv(ROOT/'paired_cluster_bootstrap.csv',index=False)
    print(summary_table.to_string(index=False));print('\nSPEAKER CLUSTER CONTRASTS:');print(pairs[(pairs.noise=='combined')].to_string(index=False))
if __name__=='__main__':main()