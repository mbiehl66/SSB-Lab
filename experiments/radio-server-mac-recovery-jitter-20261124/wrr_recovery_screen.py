#!/usr/bin/env python3
"""One-speaker weighted WRR screen for matched scheduled-inference recovery."""
import argparse, asyncio, hashlib, json, re, threading, time
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfilt
from faster_whisper import WhisperModel
from ssb.radio_server.capture import Capture
from ssb.radio_server.dsp_worker import DSPWorker
from ssb.radio_server.dsp import Receiver
from ssb.radio_server.legacy import LegacyPipeline
from ssb.radio_server.profiles import HEADER, PROFILES, RATE
from ssb.radio_server.dpdf import DpdfPackets

WEIGHTS={-10:.05,-5:.325,0:.325,5:.20,10:.10}
CALLS=0
LOCK=threading.Lock()
EVENTS=[]


def words(s):
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?",s.lower())


def sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''):h.update(chunk)
    return h.hexdigest()


def edit_counts(ref, hyp):
    a,b=words(ref),words(hyp);dp=[[0]*(len(b)+1) for _ in range(len(a)+1)];back=[[None]*(len(b)+1) for _ in range(len(a)+1)]
    for i in range(1,len(a)+1):dp[i][0]=i;back[i][0]='delete'
    for j in range(1,len(b)+1):dp[0][j]=j;back[0][j]='insert'
    for i,x in enumerate(a,1):
        for j,y in enumerate(b,1):
            options=[(dp[i-1][j-1]+(x!=y),'equal' if x==y else 'replace'),(dp[i-1][j]+1,'delete'),(dp[i][j-1]+1,'insert')]
            dp[i][j],back[i][j]=min(options,key=lambda z:z[0])
    i,j=len(a),len(b);sub=delete=insert=0
    while i or j:
        op=back[i][j]
        if op=='replace':sub+=1;i-=1;j-=1
        elif op=='delete':delete+=1;i-=1
        elif op=='insert':insert+=1;j-=1
        else:i-=1;j-=1
    return {"words":len(a),"S":sub,"D":delete,"I":insert,"errors":sub+delete+insert,
            "WRR_percent":100*(len(a)-sub-delete)/len(a),"WER_percent":100*(sub+delete+insert)/len(a)}


def choose_utterance(root):
    for speaker in sorted(root.iterdir()):
        if not speaker.is_dir():continue
        for path in sorted(speaker.glob('*/*.flac')):
            duration=sf.info(path).duration
            if not 4<=duration<=6:continue
            ident=path.stem;prefix='-'.join(ident.split('-')[:2]);trans=path.parent/(prefix+'.trans.txt')
            ref=next(line.split(' ',1)[1] for line in trans.read_text().splitlines() if line.startswith(ident+' '))
            if len(words(ref))>=10:return path,ref
    raise RuntimeError('No eligible 4–6 s LibriSpeech test-clean utterance')


def recoverable_process(self,packet):
    global CALLS,EVENTS
    with LOCK:
        ix=CALLS;CALLS+=1;target=ix==250
    if target:
        start=time.monotonic_ns();time.sleep(0.080)
        EVENTS.append({"call_index":ix,"fault":"delay80","actual_delay_ms":(time.monotonic_ns()-start)/1e6})
    return ORIGINAL(self,packet)


async def process_case(mix,mode,buffer_ms,block,fault):
    global CALLS,EVENTS
    CALLS=0;EVENTS=[]
    cfg={"dpdf_path":str(MODEL),"dpdf_profile":"dpdfnet8","dpdf_packet_ms":10,
         "dpdf_buffer_ms":buffer_ms,"dpdf_lag_samples":2654,"scheduled_neural":True,
         "async_tracking":False,"furnace":False,"solar":False,"auto_notch":False,
         "params":{},"output":{},"vad":{"mode":"cnn_gru","model_path":str(VAD),
         "attack_ms":40,"hold_ms":120,"release_ms":300,"threshold":0.5},
         "vad_control_ms":40,"reference_buffer_ms":buffer_ms,"recover_inference":True}
    if fault:DpdfPackets.process=recoverable_process
    pipe=LegacyPipeline(Receiver('af'),'dpdfnet',mode=='contest',cfg)
    capture=Capture(PROFILES[mode],pipe);capture.running=True;queue=capture.subscribe(processed=True)
    worker=DSPWorker(capture,80 if mode=='contest' else 120);capture.worker=worker;worker.start()
    output=np.zeros(len(mix),dtype='<f4');present=np.zeros((len(mix)+block-1)//block,dtype=bool)
    async def collect():
        while True:
            item=await queue.get()
            if item is None:return
            cooked,_=item;qseq=HEADER.unpack_from(cooked)[0];begin=qseq*block
            samples=np.frombuffer(cooked,dtype='<f4',offset=HEADER.size)
            output[begin:min(begin+block,len(output))]=samples[:max(0,min(block,len(output)-begin))]
            present[qseq]=True
    collector=asyncio.create_task(collect())
    start=time.monotonic();next_due=start;seq=0
    try:
        for off in range(0,len(mix),block):
            x=mix[off:off+block]
            if len(x)<block:x=np.pad(x,(0,block-len(x)))
            now_ns=time.monotonic_ns();packet=HEADER.pack(seq,now_ns,now_ns,0)+x.astype('<f4',copy=False).tobytes()
            worker.submit(packet,now_ns);seq+=1
            next_due+=len(x)/RATE;pause=next_due-time.monotonic()
            if pause>0:await asyncio.sleep(pause)
        deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            state=worker.state()
            done=state['state_processed']+state['input_expired']+state['input_evicted']>=seq
            if done and state['queue_depth']==0 and state['output_handoff']['depth']==0:break
            await asyncio.sleep(.01)
        await asyncio.sleep(.05)
        await queue.put(None);await collector
        final={"worker":worker.state(),"capture":{"receiver_resets":capture.receiver_resets,"input_missing_packets":capture.input_missing_packets},"recovery":pipe.legacy.schedule_state(),"elapsed_s":time.monotonic()-start}
    finally:
        if fault:DpdfPackets.process=ORIGINAL
        capture.running=False;await worker.stop();pipe.close()
    return output,final,list(EVENTS),int((~present).sum()),int(present.sum())


def main():
    global MODEL,VAD,ORIGINAL
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--test-clean',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--model',type=Path,required=True);p.add_argument('--vad',type=Path,required=True);p.add_argument('--whisper',type=Path,required=True)
    p.add_argument('--modes',nargs='+',choices=('contest','normal'),default=('contest','normal'))
    p.add_argument('--snrs',nargs='+',type=int,choices=(-10,-5,0,5,10),default=(-10,-5,0,5,10))
    a=p.parse_args()
    MODEL,VAD=a.model,a.vad;ORIGINAL=DpdfPackets.process
    path,ref=choose_utterance(a.test_clean);raw,sr=sf.read(path,dtype='float32');assert sr==16000 and raw.ndim==1
    speech=sosfilt(butter(4,[250,2950],btype='bandpass',fs=48000,output='sos'),resample_poly(raw,3,1)).astype('<f4')
    speech*=.08/np.sqrt(np.mean(speech**2));pre=2*RATE;post=RATE//2;length=pre+len(speech)+post
    filt=butter(4,[250,2950],btype='bandpass',fs=48000,output='sos');rows=[]
    whisper=WhisperModel(str(a.whisper),device='cpu',compute_type='int8',cpu_threads=1,num_workers=1)
    baselines={}
    for mode in a.modes:
        buffer,block=(30,256) if mode=='contest' else (25,512)
        for snr in a.snrs:
            noise=sosfilt(filt,np.random.default_rng(20261124).normal(size=length)).astype('<f4')
            noise*=.08*10**(-snr/20)/np.sqrt(np.mean(noise[pre:pre+len(speech)]**2))
            mix=noise.copy();mix[pre:pre+len(speech)]+=speech
            digest=hashlib.sha256(mix.tobytes()).hexdigest()
            for fault in ('none','delay80'):
                out,state,events,missing,delivered=asyncio.run(process_case(mix,mode,buffer,block,fault=='delay80'))
                delay=2654+48*buffer;segment=out[pre+delay:pre+len(speech)+delay]
                if len(segment)!=len(speech):raise RuntimeError('scored speech segment lost or misaligned')
                delta=None
                if fault=='none':baselines[(mode,snr)]=out.copy()
                elif (mode,snr) in baselines:
                    delta=out-baselines[(mode,snr)]
                heard,_=whisper.transcribe(resample_poly(segment,1,3).astype('float32'),language='en',beam_size=1,temperature=0,
                                           vad_filter=False,condition_on_previous_text=False,without_timestamps=True,max_new_tokens=128)
                hyp=' '.join(part.text.strip() for part in heard)
                row={"id":path.stem,"mode":mode,"snr_db":snr,"fault":fault,"fault_injection":events,
                     "reference":ref,"hypothesis":hyp,"score":edit_counts(ref,hyp),"speech_samples":len(speech),
                     "filter_activation_sample":0,"scoring_cutoff_sample":24000,"scored_segment":"complete clean speech segment after 2 s noise pre-roll; delay aligned; no speech onset removed",
                     "mixture_sha256":digest,"source_flac":str(path),"source_flac_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                     "output_sha256":hashlib.sha256(out.tobytes()).hexdigest(),
                     "paired_full_output_difference":({"rms_dbfs":round(20*np.log10(max(float(np.sqrt(np.mean(delta.astype(np.float64)**2))),1e-8)),3),
                         "changed_sample_pct":round(100*float(np.mean(np.abs(delta)>1e-7)),4),"max_abs":float(np.max(np.abs(delta)))} if delta is not None else None),
                     "missing_output_packets":missing,"delivered_output_packets":delivered,"worker":state["worker"],
                     "capture":state["capture"],"recovery":state["recovery"],"elapsed_s":round(state["elapsed_s"],3)}
                rows.append(row);a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(rows,indent=2)+'\n')
                print(mode,snr,fault,row['score'],"missingPackets",missing,"recovery",row['recovery']['neural']['recovery'],flush=True)
    weighted={}
    for mode in ('contest','normal'):
        weighted[mode]={}
        for fault in ('none','delay80'):
            by_snr={r['snr_db']:r['score'] for r in rows if r['mode']==mode and r['fault']==fault}
            weighted[mode][fault]=(None if set(by_snr)!=set(WEIGHTS) else
                {metric:round(sum(w*by_snr[snr][metric] for snr,w in WEIGHTS.items()),6)
                 for metric in ('WRR_percent','WER_percent','D','S','I')})
    summary={"weights":WEIGHTS,"weighted_descriptive":weighted,"rows":rows,
             "models":{"dpdf_sha256":sha256(MODEL),"vad_sha256":sha256(VAD),"whisper_base_en_model_bin_sha256":sha256(a.whisper/'model.bin')},
             "notes":"Single-speech test-clean screen; one Gaussian mixture per SNR reused exactly between fault/no-fault; Whisper base.en, CPU int8, beam 1. WRR is descriptive for one utterance, not inferential. No speech onset removed; fixed filters active from sample 0, with 0.5 s cutoff before pre-roll speech. Delay is 2654 calibrated model samples plus configured neural buffer."}
    a.out.write_text(json.dumps(summary,indent=2)+'\n')


if __name__=='__main__':main()
