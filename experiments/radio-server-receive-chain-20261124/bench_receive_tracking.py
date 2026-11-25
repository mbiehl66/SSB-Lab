"""Paced matched synthetic-IF replay of the actual receive DSP, not physical I/O."""
import argparse, hashlib, json, time
from pathlib import Path
import numpy as np
from scipy.signal import butter, hilbert, sosfilt
from ssb.radio_server.dsp import Receiver
from ssb.radio_server.legacy import LegacyPipeline
from ssb.radio_server.scheduled_neural import decode
RATE=48000

def read_noise(path,n=None):
    x=np.fromfile(path,dtype='<f4');x=x if n is None else x[:n]
    assert len(x) and np.isfinite(x).all()
    x=sosfilt(butter(4,[250,2950],btype='bandpass',fs=RATE,output='sos'),x).astype('<f4')
    return (x*(.08/np.sqrt(np.mean(x*x)))).astype('<f4')

def prepare(furnace,solar1,solar2):
    t=np.arange(6*RATE)/RATE
    comb=((1+.25*np.sin(2*np.pi*.9*t))*sum(.025*np.sin(2*np.pi*f*t) for f in range(600,1801,120))).astype('<f4')
    tone=(.08*np.sin(2*np.pi*1500*t)).astype('<f4')
    return {'furnace':read_noise(furnace,6*RATE),'solar1':read_noise(solar1,6*RATE),
            'solar2':read_noise(solar2),'comb':comb,'tone':tone}

def run(name,mode,x,track,model,vad,out):
    contest=mode=='contest';block=256 if contest else 512;ms=30 if contest else 35
    cfg=dict(dpdf_path=str(model),dpdf_profile='dpdfnet8',dpdf_packet_ms=10,dpdf_lag_samples=2654,
             dpdf_buffer_ms=ms,scheduled_neural=True,async_tracking=True,dpdf_state_queue_packets=8,
             recover_inference=True,dpdf_gap_policy='stride3',vad_control_ms=40,
             vad={'mode':'cnn_gru','model_path':str(vad)},params=dict(enable_bandpass=True,enable_blanker=True,enable_notch=True),output={})
    cfg.update(track)
    if_pcm=np.real(np.conj(hilbert(x))*np.exp(2j*np.pi*12000*np.arange(len(x))/RATE)).astype('<f4')
    p=LegacyPipeline(Receiver('if',side='lsb'),'dpdfnet',contest,cfg);d=p.legacy
    received=[];front=[];timeline=[];times=[];first={};last_version=-1
    original=d.request
    def trace(m):
        r=original(m)
        if m['op']=='audio':
            for ch in r['chunks']:front.append((ch['start'],decode(ch['pcm']).copy()))
        return r
    d.request=trace
    try:
        start=time.monotonic();over=0
        for i in range(0,len(if_pcm),block):
            time.sleep(max(0,start+i/RATE-time.monotonic()))
            z=if_pcm[i:i+block];a=time.perf_counter();y=p.process(z);times.append((time.perf_counter()-a)*1000)
            if time.monotonic()>start+(i+len(z))/RATE:over+=1
            assert len(y)==len(z) and np.isfinite(y).all();received.append(y)
            if d.analysis is not None and d.analysis_version!=last_version:
                last_version=d.analysis_version;status=d.tracker_status;detectors=(status or {}).get('detectors',{})
                if d.active_notches:first.setdefault('notch_s',(i+len(z))/RATE)
                for k,v in detectors.items():
                    if v['notches']:first.setdefault(k+'_notch_s',(i+len(z))/RATE)
                    if v.get('mode')=='locked':first.setdefault(k+'_lock_s',(i+len(z))/RATE)
                timeline.append(dict(sample=i+len(z),version=last_version,active=d.active_notches,tracker=status,analysis=d.analysis.state()))
        state=d.schedule_state();analysis=d.analysis.state() if d.analysis else None
        last_status=d.tracker_status;active=d.active_notches
        data=np.concatenate(received);front_pcm=np.concatenate([z for _,z in front]);assert all(k==i*480 for i,(k,_) in enumerate(front))
        np.save(out/(name+'-audio.npy'),data);np.save(out/(name+'-front.npy'),front_pcm)
        d.set_signal_mode('digital');digital=p.process(if_pcm[:block]);before=d.schedule_state()['neural']['submitted']
        p.process(if_pcm[block:2*block]);assert d.active_notches==0 and d.tracker_status is None
        assert d.schedule_state()['neural']['submitted']==before
        d.set_signal_mode('ssb');p.process(if_pcm[:block]);assert d.active_notches==0 and d.tracker_status is None
        result=dict(name=name,mode=mode,config=cfg,input_samples=len(x),if_sha256=hashlib.sha256(if_pcm.tobytes()).hexdigest(),
                    analysis=analysis,first=first,last_status=last_status,active_notches=active,tracker_timeline=timeline,
                    scheduler=state,processing_p50_ms=float(np.median(times)),processing_p99_ms=float(np.percentile(times,99)),
                    processing_max_ms=max(times),blocks=len(times),late_blocks=over,output_samples=len(data),front_samples=len(front_pcm),
                    digital_finite=bool(np.isfinite(digital).all()),mode_switch_passed=True,output_peak=float(np.max(np.abs(data))))
        (out/(name+'.json')).write_text(json.dumps(result,indent=2)+'\n');return result
    finally:p.close()

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('model',type=Path);ap.add_argument('vad',type=Path);ap.add_argument('furnace',type=Path);ap.add_argument('solar1',type=Path);ap.add_argument('solar2',type=Path);ap.add_argument('--out',type=Path,default=Path('results'));ap.add_argument('--only',nargs='+');a=ap.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    import torch;torch.set_num_threads(1)
    signals=prepare(a.furnace,a.solar1,a.solar2)
    trials=[('furnace_off','contest','furnace',{}),('furnace_on','contest','furnace',{'furnace':True}),
            ('solar1_off','contest','solar1',{}),('solar1_on','contest','solar1',{'solar':True}),
            ('solar2_off','contest','solar2',{}),('solar2_on','contest','solar2',{'solar':True}),
            ('comb_off','contest','comb',{}),('comb_both','contest','comb',{'furnace':True,'solar':True}),
            ('tone_off','contest','tone',{}),('tone_auto','contest','tone',{'auto_notch':True}),
            ('comb_both_normal','normal','comb',{'furnace':True,'solar':True})]
    for name,mode,signal,track in trials:
        if a.only and name not in a.only:continue
        r=run(name,mode,signals[signal],track,a.model,a.vad,a.out);s=r['scheduler'];m=s['monitor'] or {}
        print(name,r['first'],r['active_notches'],'p99',round(r['processing_p99_ms'],3),'late blocks',r['late_blocks'],'missing',m.get('missingSamples'),'VAD missed',s['vad_missed'],'tracking',r['analysis'],flush=True)
if __name__=='__main__':main()
