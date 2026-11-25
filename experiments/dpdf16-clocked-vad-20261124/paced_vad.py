"""Offline replay using actual VAD; apply each causal result at a fixed virtual sample time.
Experimental only; not a real-time scheduling implementation."""
import base64, hashlib, json, argparse, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from ssb.radio_server.node_ipc import NodeIPC
from ssb.radio_server.dpdf import DpdfPackets
from ssb.suppression.neural.vad_stream import VADStream
FS=48000
LAG=2654
MODEL='/mnt/data/dpdfnet8_ssb_step1000.onnx'
VAD='/mnt/data/radio_server_phase4/reference/SSB_Speech_Lab_v4_2_0/models/vad_v7_cnn_gru.pt'

def encode(a):return base64.b64encode(a.astype('<f4',copy=False).tobytes()).decode()
def decode(s):return np.frombuffer(base64.b64decode(s,validate=True),dtype='<f4')

def replay(x, contest, candidate, model=MODEL, vad=VAD, analysis_delay=960, paced=False):
    base,new,block=(30,16,256) if contest else (50,25,512)
    buf=new if candidate else base;extra=(base-buf)*48
    cfg=dict(dpdf_path=str(model),dpdf_profile='dpdfnet8',dpdf_packet_ms=10 if candidate else 20,dpdf_buffer_ms=buf,dpdf_lag_samples=LAG,params=dict(enable_bandpass=True,enable_blanker=True,enable_notch=False,low_latency=contest),output={},vad=dict(mode='cnn_gru'),solar=False,furnace=False,auto_notch=False)
    if contest:cfg['params']['blanker_mode']='classic'
    if candidate:cfg['reference_buffer_ms']=base
    d=DpdfPackets(cfg);v=VADStream(vad);node=NodeIPC('vad_experiment_worker.js','dpdfnet');result=[];frames=[];decisions=[];schedule=[];out=[];i=0;monitor=None
    timings=[];late=[];vad_times=[];missed=0;applied=0;pending=None
    ex=ThreadPoolExecutor(max_workers=1) if paced else None
    def infer(frame):
        at=time.perf_counter();q=v.process(frame);return dict(q,speech_fraction=q['speech_state']),1000*(time.perf_counter()-at)
    try:
        node.request(dict(op='init',config=cfg))
        start=time.monotonic()
        while i<len(x):
            virtual=i+extra
            stop=min(len(x),i+block,i+4800-virtual%4800)
            msg=dict(op='audio',pcm='',signal_mode='ssb',results=result)
            if schedule:
                if schedule[0][0]==virtual:
                    item=schedule.pop(0)[1]
                    if paced:
                        if item.done():
                            decision,ms=item.result();vad_times.append(ms);msg['vad_decision']=decision;applied+=1
                        else:missed+=1
                    else:msg['vad_decision']=item
                if schedule:stop=min(stop,schedule[0][0]-extra)
            assert stop>i
            # Pace by availability of the final sample of each fragment.
            due=start+stop/FS
            if paced:time.sleep(max(0,due-time.monotonic()))
            t=time.monotonic();msg['pcm']=encode(x[i:stop]);r=node.request(msg);out.append(decode(r['pcm']));monitor=r['monitor'];result=[]
            for ch in r['chunks']:
                y=d.process(decode(ch['pcm']));result.append(dict(start=ch['start'],pcm=encode(y)))
            for raw in r['vad_frames']:
                frame=decode(raw);assert len(frame)==4800;assert (stop+extra)%4800==0
                frames.append(hashlib.sha256(frame.tobytes()).hexdigest());at=stop+extra+analysis_delay
                if paced:
                    if pending is not None and not pending.done():raise RuntimeError('VAD inference backlog; abort benchmark')
                    pending=ex.submit(infer,frame.copy());schedule.append((at,pending))
                else:
                    decision,ms=infer(frame);decisions.append([at,decision]);schedule.append((at,decision));vad_times.append(ms)
            elapsed=time.monotonic()-t;timings.append(elapsed*1000)
            if paced:late.append(max(0,time.monotonic()-due-(stop-i)/FS)*1000)
            i=stop
        assert monitor is not None and monitor['missingSamples']==0 and monitor['latePackets']==0,monitor
        stats=dict(vad_applied=applied,vad_missed=missed,vad_p99_ms=float(np.percentile(vad_times,99)) if vad_times else None,vad_max_ms=max(vad_times) if vad_times else None,dsp_p99_ms=float(np.percentile(timings,99)),dsp_max_ms=max(timings),late_fragments=sum(t>0 for t in late),fragments=len(timings),max_lateness_ms=max(late) if late else None)
        return np.concatenate(out),frames,decisions,stats
    finally:
        if ex:ex.shutdown(wait=True)
        d.close();node.close()

def main():
    p=argparse.ArgumentParser();p.add_argument('audio');p.add_argument('model');p.add_argument('vad');p.add_argument('--seconds',type=int,default=12);p.add_argument('--out',default='paced_vad.json');a=p.parse_args()
    x=np.fromfile(a.audio,'<f4')[:a.seconds*FS];rows=[]
    for contest in (True,False):
        for candidate in (False,True):
            ref,frames,_,offline=replay(x,contest,candidate,a.model,a.vad)
            audio,liveframes,_,stats=replay(x,contest,candidate,a.model,a.vad,paced=True)
            e=audio-ref;row=dict(mode='contest' if contest else 'normal',candidate=candidate,seconds=len(x)/FS,samples=len(e),equal_samples=int(np.count_nonzero(e==0)),max_abs=float(np.max(abs(e))),relative_rms_error=float(np.linalg.norm(e)/np.linalg.norm(ref)),frames_equal=frames==liveframes,offline=offline,paced=stats)
            rows.append(row);Path(a.out).write_text(json.dumps(rows,indent=2)+'\n');print(row,flush=True)
if __name__=='__main__':main()
