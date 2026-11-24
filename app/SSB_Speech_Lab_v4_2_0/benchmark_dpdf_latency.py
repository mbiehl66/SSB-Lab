"""Checkpoint-specific packet/buffer experiment. No automatic quality claim."""
import argparse
import hashlib
import json
import time
from pathlib import Path
import numpy as np
from scipy.signal import correlate, correlation_lags, welch
from scipy.io.wavfile import write
from ssb.radio_server.dpdf import DpdfPackets, DPDF_SSB_MODEL, validate_schedule
from ssb.radio_server.legacy import LegacyDSP

PRODUCTION_BLOB='e0ca594ecd3b9ff7908e0359da5a1ec3eb484bfa'


def backend(x, config):
    d=DpdfPackets(config);times=[];parts=[]
    try:
        for i in range(0,len(x),d.packet_size):
            t=time.perf_counter();parts.append(d.process(x[i:i+d.packet_size]));times.append((time.perf_counter()-t)*1000)
        y=np.concatenate(parts);segments=[]
        for i in range(48000,len(x)-48000+1,48000):
            a,b=x[i:i+48000],y[i:i+48000];lags=correlation_lags(len(b),len(a));c=correlate(b,a);valid=(lags>=0)&(lags<=4080)
            j=int(np.argmax(c[valid]));lag=int(lags[valid][j]);u=a[:len(a)-lag];v=b[lag:]
            corr=float(np.dot(u,v)/max(1e-20,np.linalg.norm(u)*np.linalg.norm(v)))
            segments.append(dict(start_s=i/48000,lag_samples=lag,correlation=corr))
        return y,dict(packet_ms=d.packet_size//48,native_sr=d.native_sr,startup_padding=d.startup_padding,segments=segments,median_compute_ms=float(np.median(times)),p99_compute_ms=float(np.percentile(times,99)),max_compute_ms=max(times))
    finally:d.close()


def replay(x, config, contest, block):
    validate_schedule(config,contest,block);d=LegacyDSP('dpdfnet',contest,config);times=[];late=[];parts=[]
    try:
        start=time.monotonic()
        for i in range(0,len(x),block):
            due=start+i/48000;time.sleep(max(0,due-time.monotonic()));t=time.monotonic()
            parts.append(d.process(x[i:i+block]));end=time.monotonic()
            times.append((end-t)*1000);late.append(max(0,end-due-block/48000)*1000)
        y=np.concatenate(parts)
        return y,dict(block=block,packet_ms=d.dpdf.packet_size//48,buffer_ms=config['dpdf_buffer_ms'],blocks=len(times),median_ms=float(np.median(times)),p95_ms=float(np.percentile(times,95)),p99_ms=float(np.percentile(times,99)),max_ms=max(times),over_interval=int(sum(v>block/48 for v in times)),late_blocks=int(sum(v>0 for v in late)),max_lateness_ms=max(late),monitor=d.monitor,vad=d.vad.state() if d.vad else None,peak=float(np.max(np.abs(y))))
    finally:d.close()


def difference(a,b,shift):
    # Compare like signal time, skipping startup transients. No gain fitting.
    n=min(len(a)-shift,len(b));a=a[48000+shift:n+shift];b=b[48000:n];e=a-b
    hz,pa=welch(a,48000,nperseg=2048);_,pe=welch(e,48000,nperseg=2048)
    band=(hz>=2700)&(hz<=3400)
    return dict(max_abs=float(np.max(abs(e))),rms_error=float(np.sqrt(np.mean(e*e))),relative_rms_error=float(np.sqrt(np.mean(e*e)/max(1e-20,np.mean(a*a)))),band_2700_3400_error_to_reference_power=float(np.sum(pe[band])/max(1e-20,np.sum(pa[band]))))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('audio',help='48 kHz mono little-endian float32 PCM');p.add_argument('--model',default=str(DPDF_SSB_MODEL));p.add_argument('--profile',default='dpdfnet8');p.add_argument('--allow-nonproduction',action='store_true',help='Technical regression only, not model selection');p.add_argument('--seconds',type=int,default=10);p.add_argument('--normal',action='store_true');p.add_argument('--vad-model');p.add_argument('--out',default='dpdf_latency_results');a=p.parse_args()
    weights=Path(a.model).read_bytes();blob=hashlib.sha1(f'blob {len(weights)}\0'.encode()+weights).hexdigest()
    if not a.allow_nonproduction and (blob!=PRODUCTION_BLOB or a.profile!='dpdfnet8'):p.error('Not the established fine-tuned 16 kHz checkpoint; use --allow-nonproduction only for regression')
    x=np.fromfile(a.audio,dtype='<f4')[:a.seconds*48000];x=x[:len(x)//7680*7680]
    if len(x)<4*48000 or not np.isfinite(x).all():p.error('Need at least four seconds of finite AF after trimming')
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    result=dict(model_blob=blob,model_sha256=hashlib.sha256(weights).hexdigest(),profile=a.profile,production_checkpoint=blob==PRODUCTION_BLOB and a.profile=='dpdfnet8',source_sha256=hashlib.sha256(x.tobytes()).hexdigest(),seconds=len(x)/48000,backend=[],runs=[])
    def save():
        (out/'measurements.json').write_text(json.dumps(result,indent=2)+'\n')
    base=dict(dpdf_path=a.model,dpdf_profile=a.profile)
    arrays=[]
    for ms in (20,10):
        y,r=backend(x,dict(base,dpdf_packet_ms=ms));arrays.append(y);result['backend'].append(r);save()
    result['backend_max_abs_difference']=float(np.max(abs(arrays[0]-arrays[1])));save()
    lags=[s['lag_samples'] for r in result['backend'] for s in r['segments'] if s['correlation']>.7]
    if len(lags)<4 or max(lags)-min(lags)>2:
        result['blocker']='No stable high-confidence checkpoint lag; do not calibrate fixed alignment from these clips';save();print(result['blocker']);return
    lag=round(float(np.median(lags)));base['dpdf_lag_samples']=lag;result['calibrated_lag_samples']=lag
    base.update(params=dict(enable_bandpass=True,enable_blanker=True,enable_notch=False),output={})
    if a.vad_model:base['vad']=dict(mode='cnn_gru',model_path=a.vad_model)
    groups=[(True,[(20,30,256),(10,16,256),(10,14,128)])]
    if a.normal:groups.append((False,[(20,50,512),(10,25,512)]))
    for contest,cases in groups:
        ref=None;ref_buffer=cases[0][1]
        for ms,buffer,block in cases:
            config=dict(base,dpdf_packet_ms=ms,dpdf_buffer_ms=buffer)
            y,r=replay(x,config,contest,block);r['mode']='contest' if contest else 'normal';r['estimated_signal_delay_ms']=lag/48+buffer
            if ref is None:ref=y
            else:r['aligned_difference']=difference(ref,y,(ref_buffer-buffer)*48)
            name=f"{r['mode']}_{ms}ms_{buffer}ms_b{block}"
            write(out/(name+'.wav'),48000,y)
            result['runs'].append(r);save();print(name,{k:r[k] for k in ('p99_ms','max_ms','over_interval','late_blocks','estimated_signal_delay_ms')},flush=True)
    print('Results:',out/'measurements.json')
if __name__=='__main__':main()
