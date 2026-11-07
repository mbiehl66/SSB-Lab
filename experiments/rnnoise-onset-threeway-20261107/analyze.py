#!/usr/bin/env python3
"""Validate three-way study and summarize paired WER without tuning parameters."""
import csv,json,collections,math
from pathlib import Path
D=Path(__file__).resolve().parent
R=D/'results'
with (R/'all_matched_wer.csv').open(newline='') as f:rows=list(csv.DictReader(f))
assert len(rows)==135,(len(rows),'expected 3 clips * (clean+8 noisy) * 5 engines')
keys=[(r['clip_id'],r['noise'],r['snr_db'],r['engine']) for r in rows]
assert len(keys)==len(set(keys)),'Duplicate score keys'
for r in rows:
 assert int(r['n_ref'])==len(__import__('re').findall(r"[a-z0-9]+(?:'[a-z0-9]+)?",r['reference'].lower()))
 assert int(r['S'])+int(r['D'])+int(r['I'])==int(r['err'])
 assert abs(100*int(r['err'])/int(r['n_ref'])-float(r['wer'])) < 1e-7
alleng=['unprocessed','dpdfnet2','rn-stock','rn-fast-rise','rn-onset-floor']
noise_types=['gaussian','solar','none'];snrs=[-10,-5,0,5]
summ=[]
for noise in noise_types:
 for snr in (['clean'] if noise=='none' else [str(s) for s in snrs]):
  sample=[r for r in rows if r['noise']==noise and r['snr_db']==snr]
  for eng in alleng:
   a=[r for r in sample if r['engine']==eng]
   assert len(a)==3,(noise,snr,eng,len(a))
   d={'noise':noise,'snr_db':snr,'engine':eng,'speakers':3,'n_ref':sum(int(r['n_ref']) for r in a)}
   for c in ('S','D','I','err'):d[c]=sum(int(r[c]) for r in a)
   d['wer']=100*d['err']/d['n_ref'];summ.append(d)
with (R/'confirmed_pooled_wer.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=summ[0]);w.writeheader();w.writerows(summ)
print('Found',len(rows),'ASR cases and',len(summ),'pooled conditions. Exact reference words per condition:',[s['n_ref'] for s in summ[:5]])
print('noise   snr   raw       dpdf       rn-stock   rn-fast   rn-floor | fast-stock floor-stock (pp)')
for noise in noise_types:
 for snr in (['clean'] if noise=='none' else [str(s) for s in snrs]):
  sub={r['engine']:r for r in summ if r['noise']==noise and r['snr_db']==snr}
  fmt=lambda e:f'{sub[e]["wer"]:8.2f}'
  print(f'{noise:8s}{snr:5s}', *(fmt(e) for e in alleng),f'| {sub["rn-fast-rise"]["wer"]-sub["rn-stock"]["wer"]:+7.2f} {sub["rn-onset-floor"]["wer"]-sub["rn-stock"]["wer"]:+7.2f}')

# Comparison across 8 conditions, each speaker stays an independent cluster.
metrics=[]
for comparator in ('rn-stock','rn-fast-rise','rn-onset-floor'):
 for base in ('dpdfnet2','rn-stock'):
  if comparator==base:continue
  paired=[]
  for key in sorted(set((r['clip_id'],r['noise'],r['snr_db']) for r in rows)):
   if key[1]=='none':continue
   a=next(r for r in rows if (r['clip_id'],r['noise'],r['snr_db'])==key and r['engine']==comparator)
   b=next(r for r in rows if (r['clip_id'],r['noise'],r['snr_db'])==key and r['engine']==base)
   paired.append((float(a['wer'])-float(b['wer']),int(a['err'])-int(b['err']),int(a['n_ref'])))
  metrics.append({'comparison':f'{comparator}-vs-{base}','number_paired_cases':len(paired),
                  'fewer_errors_cases':sum(v[1]<0 for v in paired),'more_errors_cases':sum(v[1]>0 for v in paired),
                  'tied_cases':sum(v[1]==0 for v in paired),
                  'micro_pooled_wer_delta_pp':100*sum(v[1] for v in paired)/sum(v[2] for v in paired)})
(R/'paired_summary.json').write_text(json.dumps(metrics,indent=2))
print('Overall paired case comparisons:')
for m in metrics:print(m)