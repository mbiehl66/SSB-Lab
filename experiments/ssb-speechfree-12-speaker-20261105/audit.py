#!/usr/bin/env python3
"""Re-run independent data and ASR integrity tests for the frozen HF-noise pilot."""
from pathlib import Path
import csv,sys,collections,argparse
import numpy as np
from scipy import signal
from run_confirmatory import ROOT,FS,START,speaker_source,make_mixture,PROFILES
sys.path.insert(0,'/mnt/data/ssb_bandwidth_20261105')
from run_dpdf_asr import edit_distance

def audit_data(noise='white'):
 src=ROOT/'source';checked=0
 for sid in sorted(p.name for p in src.iterdir() if p.is_dir()):
  uid,reference,speech=speaker_source(sid,src)
  assert uid.startswith(sid+'-') and len(reference.split())>=25
  assert len(speech)>10*FS+6*FS
  for snr in (-5,0,5):
   clean,n,mix,realized=make_mixture(sid,speech,noise,snr)
   assert abs(realized-snr)<.0005
   assert np.max(abs(mix-clean-n))<1e-5
   assert np.sqrt(np.mean(clean[:2*FS]**2))<1e-7
   assert np.all(np.isfinite(mix)) and np.max(abs(mix))<.96
   checked+=1
 return checked

def audit_results(file):
 rows=list(csv.DictReader(Path(file).open()))
 seen=set()
 for r in rows:
  key=(r['speaker'],r['noise_type'],r['snr_db'],r['path'])
  assert key not in seen,key
  seen.add(key)
  errors,n=edit_distance(r['reference'],r['hypothesis'])
  assert (errors,n)==(int(r['errors']),int(r['reference_words'])),key
  assert abs(float(r['wer_pct'])-100*errors/n)<.00011
  assert r['path'] in ('raw','cf_light','cf_strong','direct20','direct25','light20','strong20')
  if r['path'].startswith('direct') or r['path'].endswith('20'):
   assert abs(float(r['model_delay_samples'])-640)<=128,key
 return len(rows)

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--data-only',action='store_true');args=p.parse_args()
 for noise in ('white','colored'):print(noise,'data conditions checked:',audit_data(noise))
 if not args.data_only:
  for file in sorted((ROOT/'results').glob('holdout_*.csv')):
   print(str(file.name),audit_results(file))
 print('PASS')
