#!/usr/bin/env python3
"""Freeze 2.7 kHz WER-optimized SNR profiles before validation.

For SNR <= 0 minimize pooled WER. Tie-break on quiet interval attenuation.
For SNR > 0 permit no more than +2.0 WER percentage points over raw,
then maximize measured noise attenuation. These are PROVISIONAL thresholds.
Do not retune after validation; do not use validation rows here.
"""
import argparse,csv,json,collections
p=argparse.ArgumentParser();p.add_argument('--development-csv',required=True)
p.add_argument('--out',required=True);p.add_argument('--high-snr-wer-budget-pp',type=float,default=2.)
a=p.parse_args();data=list(csv.DictReader(open(a.development_csv)))
if not data or any(r['phase']!='development' or float(r['bandwidth_khz'])!=2.7 for r in data):
 raise ValueError('Expected only 2.7 kHz development observations')
groups=collections.defaultdict(list)
for r in data:groups[float(r['snr_db']),r['profile'],r['method'],r['cap_db']].append(r)
for k,rr in groups.items():
 if len(set(x['speaker'] for x in rr))!=len(set(x['speaker'] for x in data)):
  raise ValueError(f'Incomplete speaker coverage for {k}')
agg=collections.defaultdict(list)
for (snr,profile,method,cap),rows in groups.items():
 total=sum(int(x['errors']) for x in rows);words=sum(int(x['reference_words']) for x in rows)
 att=sum(float(x['noise_only_attenuation_db']) for x in rows)/len(rows)
 agg[snr].append(dict(profile=profile,method=method,cap_db=int(cap) if cap else None,
       pooled_wer_pct=100*total/words,mean_noise_attenuation_db=att,words=words))
result={};details={}
for snr,rr in sorted(agg.items()):
 raw=next((x for x in rr if x['method']=='raw'),None)
 if raw is None:raise ValueError('Missing unfiltered WER at SNR '+str(snr))
 if snr<=0:
  rr.sort(key=lambda x:(x['pooled_wer_pct'],-x['mean_noise_attenuation_db'],x['profile']!='000'))
  selected=rr[0]
 else:
  eligible=[x for x in rr if x['pooled_wer_pct']<=raw['pooled_wer_pct']+a.high_snr_wer_budget_pp]
  eligible.sort(key=lambda x:(-x['mean_noise_attenuation_db'],x['pooled_wer_pct']))
  selected=eligible[0] if eligible else raw
 result[str(snr)]={k:selected[k] for k in ('profile','method','cap_db')}
 details[str(snr)]={'raw_wer_pct':raw['pooled_wer_pct'],'selected':selected}
with open(a.out,'w') as f:json.dump({'selected_on':'development only, bandwidth 2.7 kHz',
 'high_snr_max_added_wer_pp':a.high_snr_wer_budget_pp,'selection':result,'diagnostics':details},f,indent=2)
print(json.dumps(result,indent=2))
