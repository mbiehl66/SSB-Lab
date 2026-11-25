"""Measure post-reset DPDF attenuation, aligned to source time, not startup padding."""
import argparse, hashlib, json, math, time
from pathlib import Path
import numpy as np
from scipy.signal import butter,sosfilt
from ssb.radio_server.dpdf import DpdfPackets
FS=48000;HOP=480;LAG=2654;W=4800

def first_sustained(ok):
    # Three consecutive 100 ms windows, then a further 500 ms sustained.
    for i in range(len(ok)-7):
        if np.all(ok[i:i+8]):return (i+3)/10,(i+8)/10
    return None,None

def run(model,noise,label,snr,history_s=1):
    pre=history_s*FS;length=3*FS;total=pre+length+2880
    assert len(noise)>=total, (label,len(noise),total)
    raw=noise[:total].copy();raw=sosfilt(butter(4,[250,2950],btype='bandpass',fs=FS,output='sos'),raw).astype('float32')
    raw*=.08*10**(-snr/20)/np.sqrt(np.mean(raw[pre:pre+length]**2))
    times=[]
    def process(x):
        out=[]
        for i in range(0,len(x),HOP):
            t=time.perf_counter();y=model.process(x[i:i+HOP]);times.append((time.perf_counter()-t)*1000);out.append(y)
        return np.concatenate(out)
    model.reset();cont=process(raw)[pre+LAG:pre+LAG+length]
    model.reset();restart=process(raw[pre:])[LAG:LAG+length]
    x=raw[pre:pre+length];assert len(cont)==len(restart)==len(x)==length
    def power(y):return np.maximum(np.mean(y.reshape(-1,W)**2,axis=1),1e-15)
    att=10*np.log10(power(x)/power(restart));refatt=10*np.log10(power(x)/power(cont))
    active,cutoff=first_sustained(att>=1)
    settle,settle_cutoff=first_sustained(np.abs(att-refatt)<=1)
    return dict(noise=label,snr=snr,history_s=history_s,activation_s=active,cutoff_s=cutoff,output_key_warmup_ms=None if cutoff is None else math.ceil((cutoff+LAG/FS)*100)*10,attenuation_match_s=settle,attenuation_match_cutoff_s=settle_cutoff,attenuation_db=att.tolist(),continuous_attenuation_db=refatt.tolist(),backend_p99_ms=float(np.percentile(times,99)),backend_max_ms=max(times),startup_padding=model.startup_padding,mixture_sha256=hashlib.sha256(raw.tobytes()).hexdigest())

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('model');p.add_argument('--noise',nargs=2,action='append',default=[],metavar=('LABEL','F32'));p.add_argument('--out',default='restart-results.json');a=p.parse_args()
    model=DpdfPackets(dict(dpdf_path=a.model,dpdf_profile='dpdfnet8',dpdf_packet_ms=10));rows=[]
    noises=[('gaussian',np.random.default_rng(8).normal(size=5*FS).astype('float32'))]+[(label,np.fromfile(file,'<f4')) for label,file in a.noise]
    try:
        for label,x in noises:
            for snr in [-10,-5,0,5,10]:
                r=run(model,x,label,snr);rows.append(r);Path(a.out).write_text(json.dumps(rows,indent=2)+'\n');print(label,snr,r['activation_s'],r['cutoff_s'],r['output_key_warmup_ms'],r['attenuation_match_cutoff_s'],round(r['backend_p99_ms'],3),flush=True)
    finally:model.close()
if __name__=='__main__':main()
