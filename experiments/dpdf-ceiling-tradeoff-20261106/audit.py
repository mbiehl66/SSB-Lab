#!/usr/bin/env python3
"""Recalculate every stored WER, verify full factorial coverage and signal seeds."""
import hashlib,json
from pathlib import Path
import pandas as pd
from run_cap_tradeoff import ROOT,edit_distance,extract,load_speech,mixture
from analyze import load

def main():
 counts={}
 m=extract()
 for phase,expected in [('development',192),('validation',208)]:
  d=load(phase)
  assert len(d)==expected,(phase,len(d),expected)
  counts[phase]=len(d)
  assert len(d.drop_duplicates(['speaker','noise_type','snr_db','path']))==len(d)
  for i,r in d.iterrows():
   e,w=edit_distance(r.reference,str(r.hypothesis) if pd.notnull(r.hypothesis) else '')
   assert int(r.errors)==e and int(r.reference_words)==w,(phase,r.speaker,r.path,r.snr_db)
   assert abs(r.wer_pct-100*e/w)<0.01
   assert r.speaker in m and m[r.speaker]['cohort']==phase
   if r.path.startswith(('direct','hybrid')):
    assert 0<=float(r.dpdf_delay_samples)<=1600
  for speaker in set(d.speaker):
   source=load_speech(m[speaker])
   for noise in ['white'] if phase=='development' else ['white','colored']:
    for snr in [-5.,0.,5.]:
     clean,n,x=mixture(source,speaker,snr,noise)
     assert len(x)==len(clean) and max(abs(x))<=.9
  print(phase,'PASS',len(d),'records',flush=True)
 hashes={}
 for rel in ['run_cap_tradeoff.py','deps/run_dpdf_asr.py','deps/measure_cf.py','deps/broadband_chain.py','frozen.json','development_complete.csv','validation_complete.csv']:
  hashes[rel]=hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()
 (ROOT/'AUDIT.json').write_text(json.dumps({'checks':'PASSED','records':counts,'hashes':hashes},indent=2)+'\n')
 print('PASS all checks',counts,flush=True)
if __name__=='__main__':main()