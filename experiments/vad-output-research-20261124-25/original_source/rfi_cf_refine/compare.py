from pathlib import Path
import numpy as np,pandas as pd
R=Path(__file__).resolve().parent; O=R.parent/'rfi_vad_screen'
new=pd.read_csv(R/'detection_summary.csv'); old=pd.read_csv(O/'detection_summary.csv'); keys=['snr','method','mask','spectral']; d=pd.concat([new,old]).drop_duplicates(keys); d.to_csv(R/'detection_combined.csv',index=False)
new=pd.read_csv(R/'output_summary.csv');old=pd.read_csv(O/'output_summary.csv');keys=['snr','mask','spectral','threshold','listening'];o=pd.concat([new,old]).drop_duplicates(keys);o.to_csv(R/'output_combined.csv',index=False)
sel=d[(d.method=='other_recordings')];print('recall + fpr');print(sel.pivot(index=['mask','spectral'],columns='snr',values=['recall','fpr']).round(2).to_string());
for listen in ['raw','same_cf']:
 print('output',listen); print(o[(o.threshold==.5)&(o.listening==listen)].pivot(index=['mask','spectral'],columns='snr',values=['noise_db','speech_pct','onset_pct']).round(2).to_string())
print('threshold sensitivity -10');print(o[(o.snr==-10)&(o.listening=='raw')&o['mask'].isin([60,70,80])&o.spectral.isin([60,70,80])].pivot(index=['mask','spectral'],columns='threshold',values=['noise_db','speech_pct','onset_pct']).round(2).to_string())
# recording-specific paired performance, and flagged-excluded sensitivity (no re-calibration)
x=pd.read_csv(R/'output_observations.csv');x=x[(x.threshold==.5)&(x.listening=='raw')];a=x.groupby(['id','snr','mask','spectral'],as_index=False)[['noise_before','noise_after','speech_affected','speech_n','on_affected','on_n']].sum();a['noise_db']=10*np.log10(a.noise_before/a.noise_after);a['speech_pct']=100*a.speech_affected/a.speech_n;a['onset_pct']=100*a.on_affected/a.on_n;a.to_csv(R/'output_by_recording.csv',index=False)
print('excluding flagged 18,19');print(a[~a.id.isin([18,19])].groupby(['snr','mask','spectral'])[['noise_db','speech_pct','onset_pct']].mean().round(2).to_string());
# matched old vs new all frame checks
max_p=0;max_power=0
for f in (R/'frames').glob('*.npz'):
 z=np.load(f);b=np.load(O/'frames'/f.name);max_p=max(max_p,float(np.max(abs(z['p'][9]-b['p'][10]))));max_power=max(max_power,float(np.max(abs(z['power'][9]-b['power'][10]))));assert np.array_equal(z['lab'],b['lab']) and np.array_equal(z['quiet'],b['quiet'])
print('all replays',len(list((R/'frames').glob('*.npz'))),'max diff',max_p,max_power)
