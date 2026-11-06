#!/usr/bin/env python3
"""Summarize completed checkpoints, select development profiles and audit validation.

Speaker is the independent bootstrap cluster; noise/SNR repeat within speaker.
The bootstrap reports paired WER uncertainty, not external model validity.
"""
import csv,json,math,hashlib
from pathlib import Path
from collections import defaultdict
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parent
CAPS=[15,20,25,30,35]

def load(phase):
    folder=ROOT/'records'/phase
    items=[]
    for f in folder.glob('*.json'):
        row=json.loads(f.read_text())
        items.append(row)
    if not items:raise ValueError('No completed rows: '+phase)
    df=pd.DataFrame(items)
    df['speaker']=df['speaker'].astype(str)
    floats=['snr_db','reference_words','errors','wer_pct','noise_attenuation_db','si_sdr_db']
    for c in floats:df[c]=pd.to_numeric(df[c])
    assert df[['speaker','noise_type','snr_db','path']].duplicated().sum()==0
    for _,r in df.iterrows():
        from sys import path
        if abs(r.wer_pct-100*r.errors/r.reference_words)>0.01:raise ValueError('Score mismatch')
    df=df.sort_values(['speaker','noise_type','snr_db','path'])
    df.to_csv(ROOT/f'{phase}_complete.csv',index=False)
    return df

def summary(df):
    rows=[]
    for (noise,snr,path),g in df.groupby(['noise_type','snr_db','path']):
        rows.append(dict(noise_type=noise,snr_db=snr,path=path,
            n_speakers=g.speaker.nunique(),n_words=int(g.reference_words.sum()),
            errors=int(g.errors.sum()),wer_pct=round(100*g.errors.sum()/g.reference_words.sum(),4),
            mean_noise_atten_db=round(g.noise_attenuation_db.mean(),3),
            mean_si_sdr_db=round(g.si_sdr_db.mean(),3)))
    return pd.DataFrame(rows).sort_values(['noise_type','snr_db','path'])

def freeze(df):
    summ=summary(df)
    summ.to_csv(ROOT/'development_summary.csv',index=False)
    selected={}
    for snr,g in summ[summ.noise_type=='white'].groupby('snr_db'):
        g=g[g.n_speakers==4].copy()
        direct=g[g.path.str.startswith('direct_')]
        cands=g[g.path.str.startswith(('direct_','hybrid_'))]
        baseline=g[g.path=='raw'].iloc[0]
        best_direct=direct.sort_values('wer_pct').iloc[0]
        if snr<=0:
            # WER primary; noise secondary for practically tied WER (one error among development words).
            best=cands.sort_values(['wer_pct','mean_noise_atten_db'],ascending=[True,False]).iloc[0]
            best_wer=float(best.wer_pct)
            ties=cands[cands.wer_pct<=best_wer+100/cands.n_words.min()+0.0001]
            win=ties.sort_values(['mean_noise_atten_db','wer_pct'],ascending=[False,True]).iloc[0]
        else:
            # High-SNR non-inferiority is defined both against raw input and against best direct-DPDF.
            admissible=cands[(cands.wer_pct<=baseline.wer_pct+2.0)&
                              (cands.wer_pct<=best_direct.wer_pct+3.0)]
            if admissible.empty:
                win=best_direct
            else:
                win=admissible.sort_values(['mean_noise_atten_db','wer_pct'],ascending=[False,True]).iloc[0]
        path=win.path
        if path.startswith('direct_'):
            cfg={'kind':'direct','profile':'bypass','cap':int(path.split('_')[-1])}
        else:
            a=path.rsplit('_',1);cfg={'kind':'hybrid','profile':a[0].replace('hybrid_',''),'cap':int(a[1])}
        cfg.update({'development_wer':round(float(win.wer_pct),3),'development_attenuation_db':round(float(win.mean_noise_atten_db),2),
                    'raw_wer':round(float(baseline.wer_pct),3),'best_direct_wer':round(float(best_direct.wer_pct),3)})
        selected[str(float(snr))]=cfg
    (ROOT/'frozen.json').write_text(json.dumps(selected,indent=2)+'\n')
    return selected

def paired(df,a,b,snr,noise='white',boots=12000,seed=20261106):
    g=df[(df.snr_db==snr)&(df.noise_type==noise)&df.path.isin([a,b])]
    pv=g.pivot(index='speaker',columns='path',values=['errors','reference_words'])
    if (a not in pv.errors or b not in pv.errors):return None
    A=pv.errors[a].to_numpy(float);B=pv.errors[b].to_numpy(float);W=pv.reference_words[a].to_numpy(float)
    assert (pv.reference_words[a]==pv.reference_words[b]).all()
    rng=np.random.default_rng(seed)
    ix=rng.integers(0,len(W),size=(boots,len(W)))
    dif=100*(B[ix].sum(axis=1)-A[ix].sum(axis=1))/W[ix].sum(axis=1)
    return dict(delta_pp=round(float(100*(B.sum()-A.sum())/W.sum()),3),ci_low=round(float(np.quantile(dif,.025)),3),
                ci_high=round(float(np.quantile(dif,.975)),3),speakers=len(W))

if __name__=='__main__':
 import sys
 phase=sys.argv[1] if len(sys.argv)>1 else 'development'
 df=load(phase)
 s=summary(df);s.to_csv(ROOT/f'{phase}_summary.csv',index=False)
 print(s.to_string(index=False))
 if phase=='development':print('FROZEN',freeze(df))