"""Exact word-weighted WER and mean SI-SDR. Require complete matched speaker cohorts."""
from __future__ import annotations
import csv,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
DATA=[('development','results.csv',3),('heldout_speakers','validation.csv',2)]
VARIANTS=[('Unfiltered mixture','raw','000',''),('Receiver front-end','front','000',''),
 ('W05/T15/S25 only','conv','W05T15S25',''),
 ('Front → DPDF','dpdf','000',''),('W05/T15/S25 → DPDF','dpdf','W05T15S25',''),
 ('Front → DPDF cap20','dpdf_cap','000','20.0'),('W05/T15/S25 → DPDF cap20','dpdf_cap','W05T15S25','20.0'),
 ('Unfiltered → DPDF','dpdfraw','000',''),('Unfiltered → DPDF cap20','dpdfraw_cap','000','20.0')]

def summarize():
 out=[]
 for cohort,file,ncase in DATA:
  d=list(csv.DictReader((ROOT/file).open()))
  for snr in (-10,-5,0,5,10):
   for label,kind,profile,cap in VARIANTS:
    rows=[r for r in d if int(r['snr'])==snr and r['kind']==kind and r['profile']==profile and r['cap_db']==cap]
    assert len({r['id'] for r in rows})==len(rows),(cohort,snr,kind,profile,cap,'duplicate')
    if len(rows)!=ncase:continue
    n=sum(int(r['nwords']) for r in rows)
    errors=sum(int(r['errors']) for r in rows)
    out.append({'cohort':cohort,'snr_db':snr,'variant':label,'n_speakers':ncase,'reference_words':n,'errors':errors,
       'wer_pct':round(100*errors/n,3),'mean_si_sdr_db':round(sum(float(r['si_sdr_db']) for r in rows)/ncase,3)})
 keys=['cohort','snr_db','variant','n_speakers','reference_words','errors','wer_pct','mean_si_sdr_db']
 with (ROOT/'summary.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(out)
 print('Wrote',len(out),'matched summaries')
if __name__=='__main__':summarize()