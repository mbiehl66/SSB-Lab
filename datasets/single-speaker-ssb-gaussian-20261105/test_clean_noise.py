#!/usr/bin/env python3
"""Integrity check: exact target SNR, additive components, no clipping."""
from pathlib import Path
import argparse,json
import numpy as np
import soundfile as sf
def rms(x):
 return np.sqrt(np.mean(np.asarray(x,dtype=np.float64)**2))
def verify(root):
 root=Path(root);m=json.loads((root/'manifest.json').read_text())
 count=0
 for sid,case in m['cases'].items():
  assert case['target_id'].split('-')[0]==sid
  assert all(x.split('-')[0]==sid for x in case['warmup_ids'])
  assert case['reference']
  for snr,entry in case['tracks'].items():
   audio={}
   for k,path in entry['audio'].items():
    x,sr=sf.read(root/path,dtype='float64')
    assert sr==16000 and np.isfinite(x).all() and np.max(np.abs(x))<.99
    audio[k]=x
   assert all(len(v)==len(audio['raw']) for v in audio.values())
   a=audio['clean'];n=audio['noise'];raw=audio['raw']
   assert np.max(np.abs(raw-a-n))<0.00008
   i=10*16000
   measured=20*np.log10(rms(a[i:])/rms(n[i:]))
   assert abs(measured-float(snr))<.05,(sid,snr,measured)
   count+=1
 return count
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--root',default='.')
 args=parser.parse_args()
 print('PASS:',verify(args.root),'speaker/SNR conditions')
