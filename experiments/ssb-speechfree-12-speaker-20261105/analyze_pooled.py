#!/usr/bin/env python3
"""Same-speaker / different-noise family paired WER contrasts with cluster bootstrap."""
import pandas as pd,numpy as np
from pathlib import Path
from analyze import load
ROOT=Path(__file__).parent
m=load(); sub=m[m.path.isin(['raw','direct20','light20'])]
rows=[]; rng=np.random.default_rng(20261105)
for snr,g in sub.groupby('snr_db'):
 pivot=g.pivot_table(index=['speaker','noise_type'],columns='path',values=['errors','reference_words'],aggfunc='first')
 speakers=sorted(g.speaker.unique())
 assert len(speakers)==12 and len(pivot)==24,(snr,len(speakers),len(pivot))
 words=pivot['reference_words']['raw'].to_numpy(float)
 for path in ['raw','direct20','light20']:
  e=pivot['errors'][path].to_numpy(float)
  rows.append(dict(snr_db=snr,method=path,noise_family='both',n_speakers=12,n_conditions=24,
       reference_words=int(words.sum()),errors=int(e.sum()),wer_pct=round(100*e.sum()/words.sum(),3)))
 # cluster both noise realizations of the same speaker into each bootstrap unit
 per=pivot.groupby(level='speaker').sum()
 w=per['reference_words']['raw'].to_numpy(float)
 e0=per['errors']['direct20'].to_numpy(float)
 e1=per['errors']['light20'].to_numpy(float)
 idx=rng.integers(0,len(w),size=(20000,len(w)))
 diffs=100*(e1[idx].sum(axis=1)-e0[idx].sum(axis=1))/w[idx].sum(axis=1)
 lo,hi=np.quantile(diffs,[0.025,.975])
 rows.append(dict(snr_db=snr,method='light20-minus-direct20',noise_family='both',n_speakers=12,n_conditions=24,
  reference_words=int(w.sum()),errors=int(e1.sum()-e0.sum()),wer_pct=round(100*(e1.sum()-e0.sum())/w.sum(),3),
  ci95_low_pp=round(float(lo),3),ci95_high_pp=round(float(hi),3)))
a=pd.DataFrame(rows);a.to_csv(ROOT/'results'/'combined_results.csv',index=False)
print(a.to_string(index=False))
