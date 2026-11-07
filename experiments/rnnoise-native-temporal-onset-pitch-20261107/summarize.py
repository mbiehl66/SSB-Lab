#!/usr/bin/env python3
"""Summarize RNNoise causal native gain experiment; never choose a holdout winner."""
from pathlib import Path
import pandas as pd
HERE=Path(__file__).parent
DEV1=HERE.parent/'temporal_v1/development/observations.csv'
PITCH=HERE/'development_pitch/observations.csv'
PITCHOFF=HERE/'development_pitchoff/observations.csv'
GATED=HERE/'development/observations.csv'
HOLD=HERE/'holdout/observations.csv'
REPORT=HERE/'results';REPORT.mkdir(exist_ok=True)

def validate(df,config,expected_n):
 subset=df[df.config==config]
 assert len(subset)==expected_n,(config,len(subset),expected_n)
 assert not subset.duplicated(['clip_id','noise','snr_db','config']).any(),config
 assert (subset['S']+subset['D']+subset['I']==subset['err']).all(),config
 return subset

def aggregate(d):
 s=d.groupby(['noise','snr_db','config'],as_index=False).agg(N=('n_ref','sum'),S=('S','sum'),D=('D','sum'),I=('I','sum'),E=('err','sum'),speaker_n=('speaker_id','nunique'))
 s['wer']=100*s.E/s.N
 assert (s.S+s.D+s.I==s.E).all()
 return s

d1=pd.read_csv(DEV1)
p=pd.read_csv(PITCH)
q=pd.read_csv(PITCHOFF)
g=pd.read_csv(GATED)
h=pd.read_csv(HOLD)
parts=[validate(d1,c,16) for c in ('raw','dpdfnet2','stock','smooth080')]
parts += [validate(p,c,16) for c in ('pitch05','gate025_sm80_pitch05')]
parts += [validate(q,c,16) for c in ('pitch00','gate025_sm80_pitch00')]
parts += [validate(g,c,8) for c in ('gate025','gate040','gate025_sm80','gate040_sm80')]
dev=pd.concat(parts,ignore_index=True);dev_summary=aggregate(dev)
dev_summary.to_csv(REPORT/'development_by_snr.csv',index=False)
# Confirmation is a separately designed frozen set, not used to choose configurations.
for c in ('raw','dpdfnet2','stock','smo80','pitch05','gate025_sm80_pitch05'):
 if len(h[h.config==c])!=16:
  print(f'CONFIRMATION INCOMPLETE: {c} {len(h[h.config==c])}/16')
  exit(1)
 hold=validate(h,c,16)
hold_summary=aggregate(h);hold_summary.to_csv(REPORT/'confirmation_by_snr.csv',index=False)
print('DEVELOPMENT')
print(dev_summary[dev_summary.config.isin(['raw','dpdfnet2','stock','smooth080','pitch00','pitch05','gate025_sm80_pitch05'])].pivot(index=['noise','snr_db'],columns='config',values='wer').round(1).to_string())
print('\nCONFIRMATION')
print(hold_summary.pivot(index=['noise','snr_db'],columns='config',values='wer').round(1).to_string())
for k,df in [('development',dev),('confirmation',h)]:
 group=df.groupby('config').agg(S=('S','sum'),D=('D','sum'),I=('I','sum'),E=('err','sum'),N=('n_ref','sum'))
 group['wer']=100*group.E/group.N
 print('\n',k,group[['wer','S','D','I','N']].round(2).to_string())
# Stable exact comparison by condition (not significance):
win=[]
for _,row in hold_summary[hold_summary.config!='dpdfnet2'].iterrows():
 d=hold_summary[(hold_summary.noise==row.noise)&(hold_summary.snr_db==row.snr_db)&(hold_summary.config=='dpdfnet2')].iloc[0]
 win.append(dict(noise=row.noise,snr_db=row.snr_db,config=row.config,delta_wer_vs_DPDF_pp=row.wer-d.wer, beats_DPDF=bool(row.wer<d.wer)))
win=pd.DataFrame(win);win.to_csv(REPORT/'confirmation_vs_dpdf.csv',index=False)
print('\nWINNER COUNTS VS DPDF',win.groupby('config').beats_DPDF.agg(['sum','count']))