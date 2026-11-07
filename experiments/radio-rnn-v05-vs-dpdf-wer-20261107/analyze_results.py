#!/usr/bin/env python3
"""Aggregate paired word errors and report performance without hiding insertions or SNR heterogeneity."""
from pathlib import Path
import pandas as pd,numpy as np
root=Path(__file__).resolve().parent
D=pd.read_csv(root/'results/all_paired_wer.csv')
assert len(D)==3*9*6,len(D)
assert D[['n_ref','S','D','I','err']].notnull().all().all()
assert (D.S+D.D+D.I==D.err).all()
assert set(D.engine)=={'unprocessed','dpdfnet2','radio_v04_90','radio_v05_pure','radio_v05_90','radio_v05_85'}
# A paired design: same clip, noise and SNR for every engine.
assert D.groupby(['clip_id','noise','snr_db']).engine.nunique().eq(6).all()
G=D.groupby(['noise','snr_db','engine'],dropna=False,as_index=False).agg(n_clips=('clip_id','size'),n_speakers=('speaker_id','nunique'),n_ref=('n_ref','sum'),S=('S','sum'),D=('D','sum'),I=('I','sum'),err=('err','sum'))
G['wer_pct']=(100*G.err/G.n_ref).round(3)
G.to_csv(root/'results/pooled_verified.csv',index=False)
P=G[(G.noise!='none')].pivot_table(index=['noise','snr_db'],columns='engine',values='wer_pct')
order=['unprocessed','dpdfnet2','radio_v04_90','radio_v05_pure','radio_v05_90','radio_v05_85']
P=P[order]
P.to_csv(root/'results/compact_comparison.csv')
A=D[D.noise!='none'].groupby('engine')[['n_ref','S','D','I','err']].sum().reset_index()
A['wer_pct']=(100*A.err/A.n_ref).round(3)
A.to_csv(root/'results/overall.csv',index=False)
B=D[D.noise!='none'].pivot(index=['clip_id','noise','snr_db'],columns='engine',values='err')
N=D[D.noise!='none'].pivot(index=['clip_id','noise','snr_db'],columns='engine',values='n_ref')
assert N.nunique(axis=1).eq(1).all()
with (root/'results/score_differences.txt').open('w') as f:
 for engine in order[2:]:
  v=B[engine]-B['dpdfnet2']
  msg=f'{engine}: DPDF lower errors in {(v>0).sum()}/{len(v)} cases, equal {(v==0).sum()}, Radio lower {(v<0).sum()}, median excess errors {v.median()}, range {v.min()}..{v.max()}'
  print(msg);print(msg,file=f)
 print('POOLED\n'+P.to_string()); print('OVERALL\n'+A.to_string(index=False))