#!/usr/bin/env python3
"""Fixed-profile WER analysis with paired speaker-cluster uncertainty."""
from __future__ import annotations
import json,csv,collections
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).parent
N_BOOT=10000
ORDER=['raw','cf_light','cf_strong','direct20','direct25','light20','strong20']

def load():
 parts=list((ROOT/'results').glob('holdout_*.csv'))
 if not parts:raise RuntimeError('No result files')
 tab=pd.concat([pd.read_csv(p) for p in parts],ignore_index=True)
 k=['speaker','noise_type','snr_db','path']
 dups=tab.duplicated(k,keep=False)
 if dups.any():
  # Multiple processes may overlap the speaker boundary; duplicate measurements
  # must agree on word-error counts; retain first and report duplicates.
  for _,g in tab.loc[dups].groupby(k):
   if g.errors.nunique()!=1 or g.reference_words.nunique()!=1:
    raise RuntimeError(f'Non-identical duplicate scores: {g[k+ ["errors"]]}')
  tab=tab.drop_duplicates(k)
 tab=tab.sort_values(['noise_type','snr_db','speaker','path'])
 return tab

def analyze(data):
 results=[]; contrasts=[]
 rng=np.random.default_rng(20261105)
 for (noise,snr),grp in data.groupby(['noise_type','snr_db'],sort=True):
  keys=grp.groupby('speaker').path.apply(set)
  nwords=grp.groupby('speaker').reference_words.nunique()
  assert (nwords==1).all()
  required=set(ORDER) if noise=='white' else {'raw','direct20','light20'}
  if not all(required.issubset(k) for k in keys):
   raise RuntimeError(f'Incomplete paths {noise}/{snr}: {keys.to_dict()}')
  uniq_speakers=sorted(keys.index)
  for path in ORDER:
   if path not in required:continue
   g=grp[grp.path==path]
   wer=100*g.errors.sum()/g.reference_words.sum()
   results.append(dict(noise_type=noise,snr_db=snr,path=path,n_speakers=len(uniq_speakers),
     reference_words=int(g.reference_words.sum()),errors=int(g.errors.sum()),wer_pct=round(wer,3),
     mean_si_sdr_db=round(float(g.si_sdr_db.mean()),3),
     mean_noise_attenuation_db=round(float(g.noise_attenuation_db.mean()),3)))
  for alternative in ['cf_light','cf_strong','direct25','light20','strong20','raw']:
   if alternative not in required:continue
   piv=grp[grp.path.isin(['direct20',alternative])].pivot(index='speaker',columns='path',values=['errors','reference_words'])
   err_a=piv['errors']['direct20'].to_numpy(float)
   err_b=piv['errors'][alternative].to_numpy(float)
   words=piv['reference_words']['direct20'].to_numpy(float)
   assert np.array_equal(words,piv['reference_words'][alternative].to_numpy(float))
   delta=100*(err_b.sum()-err_a.sum())/words.sum()
   idx=rng.integers(0,len(words),size=(N_BOOT,len(words)))
   boot=100*(err_b[idx].sum(axis=1)-err_a[idx].sum(axis=1))/words[idx].sum(axis=1)
   lo,hi=np.quantile(boot,[.025,.975])
   contrasts.append(dict(noise_type=noise,snr_db=snr,comparison=alternative+' - direct20',
      delta_wer_pp=round(float(delta),3),ci95_low_pp=round(float(lo),3),
      ci95_high_pp=round(float(hi),3),n_speakers=len(words)))
 return pd.DataFrame(results),pd.DataFrame(contrasts)

if __name__=='__main__':
 data=load()
 summary,delta=analyze(data)
 summary.to_csv(ROOT/'results'/'summary.csv',index=False)
 delta.to_csv(ROOT/'results'/'paired_contrasts.csv',index=False)
 print(summary.pivot_table(index=['noise_type','snr_db'],columns='path',values='wer_pct').round(2).to_string())
 print(delta[delta.comparison.isin(['light20 - direct20','strong20 - direct20'])].to_string(index=False))
 print('ROWS',len(data))
