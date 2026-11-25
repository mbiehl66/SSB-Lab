"""Paced AF replay; reports compute deadlines, not acoustic latency or WER."""
import argparse
import hashlib
import json
import time
from pathlib import Path
import numpy as np
from scipy.signal import correlate, correlation_lags
from ssb.radio_server.dpdf import DpdfPackets
from ssb.radio_server.legacy import LegacyDSP


def alignment(x, config):
    d=DpdfPackets(config)
    try:
        x=x[:len(x)//960*960]
        y=np.concatenate([d.process(x[i:i+960]) for i in range(0,len(x),960)])
        results=[]
        for i in range(48000,len(x)-48000,48000):
            a,b=x[i:i+48000],y[i:i+48000]
            lag=correlation_lags(len(b),len(a));c=correlate(b,a)
            ok=(lag>=0)&(lag<=4080);j=np.argmax(c[ok])
            results.append(dict(start_s=i/48000,lag_samples=int(lag[ok][j]),correlation=float(c[ok][j]/np.sqrt(max(1e-20,np.sum(a*a)*np.sum(b*b))))))
        return dict(startup_padding=d.startup_padding,segments=results)
    finally:d.close()


def replay(x, kind, block, config):
    d=LegacyDSP(kind,block<=256,config);times=[];late=[];out=[]
    x=x[:len(x)//block*block]
    try:
        start=time.monotonic()
        for i in range(0,len(x),block):
            due=start+i/48000;time.sleep(max(0,due-time.monotonic()))
            t=time.monotonic();out.append(d.process(x[i:i+block]));end=time.monotonic()
            times.append((end-t)*1000);late.append(max(0,end-due-block/48000)*1000)
        y=np.concatenate(out)
        return dict(engine=kind,block=block,seconds=len(x)/48000,blocks=len(times),p50_ms=float(np.median(times)),p95_ms=float(np.percentile(times,95)),p99_ms=float(np.percentile(times,99)),max_ms=max(times),over_block=int(sum(v>block/48 for v in times)),late_blocks=int(sum(v>0 for v in late)),max_lateness_ms=max(late),peak=float(np.max(abs(y))),finite=bool(np.isfinite(y).all()),monitor=d.monitor,output=d.output_meter,vad=d.vad.state() if d.vad else None,nominal_delay_ms=d.delay_ms,startup_padding=d.dpdf.startup_padding if d.dpdf else None)
    finally:d.close()


def main():
    p=argparse.ArgumentParser();p.add_argument('audio');p.add_argument('model');p.add_argument('profile');p.add_argument('--vad-model');p.add_argument('--seconds',type=int,default=10);p.add_argument('--out',default='neural_output_measurements.json');a=p.parse_args()
    x=np.fromfile(a.audio,dtype='<f4')[:a.seconds*48000]
    model=dict(dpdf_path=a.model,dpdf_profile=a.profile)
    result=dict(source=a.audio,model_sha256=hashlib.sha256(Path(a.model).read_bytes()).hexdigest(),profile=a.profile,alignment=alignment(x,model),runs=[])
    lags=[s['lag_samples'] for s in result['alignment']['segments'] if s['correlation']>.7]
    # Use fixed lag only when all high-confidence segments agree.
    if lags and len(set(lags))==1:model['dpdf_lag_samples']=lags[0]
    params=dict(enable_bandpass=True,enable_blanker=True,enable_notch=False)
    vad=dict(mode='cnn_gru',model_path=a.vad_model) if a.vad_model else dict(mode='webrtc')
    cases=[('conventional',256,dict(params=params)),('conventional',256,dict(params=params,output={},vad={'mode':'dual'})),('dpdfnet',256,dict(params=params,**model,output={},vad=vad)),('dpdfnet',512,dict(params=params,**model,output={},vad=vad))]
    for kind,block,c in cases:
        r=replay(x,kind,block,c);result['runs'].append(r);Path(a.out).write_text(json.dumps(result,indent=2)+'\n');print(kind,block,{k:r[k] for k in ['p50_ms','p99_ms','max_ms','over_block','late_blocks','vad']},flush=True)
if __name__=='__main__':main()
