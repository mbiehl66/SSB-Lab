#!/usr/bin/env python3
"""Hash-check exact production weights and smoke-test DPDF/VAD inference."""
import argparse, hashlib, json, pathlib, platform, sys, time
import numpy as np

p=argparse.ArgumentParser()
p.add_argument('--dpdf',required=True)
p.add_argument('--vad',required=True)
p.add_argument('--out',required=True)
a=p.parse_args()

def digest(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

expected_dpdf='cf95fcd809f406b90c1d3895099e7bc7c7bdb02a136edc39b2ac69863a180b37'
expected_vad='e5b5b7eb56dc6278c689cb2f6811fad000580ec4ea82bacd617ec194b7eb63f0'
models={}
for name,path,want in [('dpdf',a.dpdf,expected_dpdf),('vad',a.vad,expected_vad)]:
    got=digest(path)
    if got!=want:raise SystemExit(f'{name} checkpoint hash mismatch: {got}')
    models[name]={'path':str(pathlib.Path(path).resolve()),'bytes':pathlib.Path(path).stat().st_size,'sha256':got}

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/'app'/'SSB_Speech_Lab_v4_2_0'))
from ssb.radio_server.dpdf import DpdfPackets
from ssb.suppression.neural.vad_stream import VADStream

rng=np.random.default_rng(7300)
t=np.arange(48_000,dtype=np.float32)/48_000
x=(.06*np.sin(2*np.pi*700*t)+.015*rng.standard_normal(len(t))).astype(np.float32)
d=DpdfPackets({'dpdf_path':a.dpdf,'dpdf_profile':'dpdfnet8','dpdf_packet_ms':10})
t0=time.perf_counter();ys=[]
try:
    for i in range(0,len(x),d.packet_size):ys.append(d.process(x[i:i+d.packet_size]))
finally:d.close()
dpdf_elapsed=(time.perf_counter()-t0)*1000
y=np.concatenate(ys)
if y.shape!=x.shape or not np.isfinite(y).all():raise SystemExit('DPDF smoke output invalid')

v=VADStream(a.vad)
vad_ms=[];frames=0;probability=None;state=None
try:
    for i in range(0,len(x),4800):
        t0=time.perf_counter();r=v.process(x[i:i+4800]);vad_ms.append((time.perf_counter()-t0)*1000)
        frames+=r['new_frames'];probability=r['probability'];state=r['speech_state']
finally:
    del v
result={'python':sys.version,'platform':platform.platform(),'models':models,
        'dpdf_smoke':{'profile':'dpdfnet8','sample_rate':16000,'input_seconds':1,'packet_ms':10,
                      'packets':len(ys),'elapsed_ms':round(dpdf_elapsed,3),'finite':bool(np.isfinite(y).all()),
                      'startup_padding_samples':d.startup_padding if hasattr(d,'startup_padding') else None},
        'vad_smoke':{'type':'CNN-GRU v7','input_seconds':1,'packets':len(vad_ms),
                     'completed_frames':frames,'inference_packet_ms':{'median':round(float(np.median(vad_ms)),3),
                     'p95':round(float(np.percentile(vad_ms,95)),3),'max':round(float(max(vad_ms)),3)},
                     'last_probability':probability,'last_speech_state':state}}
pathlib.Path(a.out).write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
