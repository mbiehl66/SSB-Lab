#!/usr/bin/env python3
"""Reproduce stock DPDFNet 8-kHz ONNX baseline on prepared 8-kHz evaluation WAVs.

Matches CEVA's published win/hop/Vorbis STFT, recursive state initialization,
one-frame streaming step, post-ISTFT advance and output-length convention.
A direct local implementation, not the upstream runtime-parity-validated build.
Never use output as trained checkpoint. No attenuation cap or dry-signal mix.
"""
import argparse
import csv
import json
import time
from pathlib import Path

import librosa
import numpy as np
import onnxruntime as ort
import soundfile as sf


def model_session(path):
    o=ort.SessionOptions()
    o.intra_op_num_threads=1
    o.inter_op_num_threads=1
    return ort.InferenceSession(str(path),sess_options=o,providers=['CPUExecutionProvider'])


def state_init(session):
    meta=session.get_modelmeta().custom_metadata_map
    if int(meta['sample_rate'])!=8000:
        raise ValueError('not an 8-kHz model')
    state=np.zeros(int(meta['state_size']),dtype=np.float32)
    offset=0
    for name in ('erb_norm','spec_norm'):
        q=np.fromstring(meta[name+'_init'],sep=',',dtype=np.float32)
        n=int(meta[name+'_state_size'])
        if len(q)!=n:raise ValueError(f'incorrect {name} state init size')
        state[offset:offset+n]=q
        offset+=n
    return state


def enhance(session,init_state,audio):
    nfft=160;hop=80
    z=np.sin(.5*np.pi*(np.arange(nfft)+.5)/(nfft/2))
    win=np.sin(.5*np.pi*z*z)
    x=np.pad(np.asarray(audio,dtype=np.float32),(0,nfft))
    c=librosa.stft(x,n_fft=nfft,hop_length=hop,win_length=nfft,window=win,center=True,pad_mode='reflect').T
    s=np.ascontiguousarray(np.stack((c.real,c.imag),axis=-1),np.float32)
    state=init_state.copy()
    frames=[]
    t0=time.perf_counter()
    for i in range(len(s)):
        out,state=session.run(['spec_e','state_out'],{'spec':s[None,i:i+1], 'state_in':state})
        frames.append(out[0,0])
    inference_seconds=time.perf_counter()-t0
    en=np.stack(frames)
    complex_s=(en[...,0]+1j*en[...,1]).T.astype(np.complex64)
    y=librosa.istft(complex_s,hop_length=hop,win_length=nfft,window=win,center=True)
    y=np.concatenate([y[nfft*2:],np.zeros(nfft*2,dtype=np.float32)])
    y=y[:len(audio)]
    if len(y)<len(audio): y=np.pad(y,(0,len(audio)-len(y)))
    if not np.isfinite(y).all():raise ValueError('invalid output')
    return y,inference_seconds,len(s)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--onnx',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    m=model_session(a.onnx)
    init_state=state_init(m)
    j=json.loads(a.manifest.read_text())
    a.output.mkdir(parents=True,exist_ok=True)
    results=[]
    for i,r in enumerate(j['rows']):
        f=a.manifest.parent / r['input']
        x,rate=sf.read(f,dtype='float32')
        if rate!=8000:raise ValueError(f'wrong rate {rate}: {f}')
        y,sec,n=enhance(m,init_state,x)
        sf.write(a.output/r['input'],y,8000,subtype='FLOAT')
        results.append(dict(name=r['input'],snr_db=r['snr_db'],speaker=r['speaker'],rtf=sec/(len(x)/8000),frames=n,inference_s=sec))
        print(f'{i+1:>2}/32 {r["input"]} RTF={results[-1]["rtf"]:.3f}',flush=True)
    with (a.output/'inference_rtf.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(results[0]));writer.writeheader();writer.writerows(results)
    print('DONE',json.dumps({'files':len(results),'rtf_mean':np.mean([r['rtf'] for r in results])}))


if __name__=='__main__':main()