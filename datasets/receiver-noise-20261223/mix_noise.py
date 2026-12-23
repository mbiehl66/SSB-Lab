#!/usr/bin/env python3
"""Mix a chosen noise excerpt with clean speech at a whole-clip RMS SNR."""
import argparse, hashlib, json
from pathlib import Path
import numpy as np
from scipy.io import wavfile

def read(p):
    fs,x=wavfile.read(p)
    if fs!=16000 or x.ndim!=1 or x.dtype!=np.int16:
        raise ValueError(f'{p}: expected mono 16 kHz PCM16')
    return fs,x.astype(np.float64)/32768

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--speech',type=Path,required=True)
    p.add_argument('--noise',type=Path,required=True)
    p.add_argument('--snr-db',type=float,required=True)
    p.add_argument('--offset-samples',type=int,default=0)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    fs,s=read(a.speech); _,n=read(a.noise)
    if a.offset_samples<0 or a.offset_samples+len(s)>len(n):
        raise ValueError('Noise must contain the full speech length after the offset')
    n=n[a.offset_samples:a.offset_samples+len(s)]
    rs=np.sqrt(np.mean(s*s)); rn=np.sqrt(np.mean(n*n))
    if min(rs,rn)<=0: raise ValueError('Zero RMS input')
    gain=rs/(rn*10**(a.snr_db/20))
    n=n*gain
    scale=min(1.,0.95/max(np.max(np.abs(s+n)),np.max(np.abs(s)),np.max(np.abs(n))))
    s=s*scale; n=n*scale
    a.out.mkdir(parents=True,exist_ok=True)
    for name,x in [('speech',s),('noise',n),('mixture',s+n)]:
        wavfile.write(a.out/(name+'.wav'),fs,x.astype(np.float32))
    info=dict(speech=str(a.speech),noise=str(a.noise),offset_samples=a.offset_samples,
              requested_snr_db=a.snr_db,measured_component_snr_db=float(20*np.log10(np.sqrt(np.mean(s*s))/np.sqrt(np.mean(n*n)))),
              noise_gain=gain,shared_scale=scale,rate=fs,definition='RMS over entire speech-length interval, including pauses',
              input_sha256={str(q):hashlib.sha256(q.read_bytes()).hexdigest() for q in [a.speech,a.noise]})
    (a.out/'mix.json').write_text(json.dumps(info,indent=2)+'\n')
if __name__=='__main__': main()
