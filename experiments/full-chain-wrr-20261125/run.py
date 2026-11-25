"""Matched full server waveform WRR screen; no deadline or hardware claim."""
import os, sys, json, hashlib, time, re, argparse, itertools
from pathlib import Path
os.environ.setdefault("OMP_NUM_THREADS","1")
os.environ.setdefault("OPENBLAS_NUM_THREADS","1")
import numpy as np
import soundfile as sf
from scipy import signal as sg
from faster_whisper import WhisperModel
from ssb.radio_server.controlled_pipeline import ControlledPipeline
from ssb.radio_server.capture import Capture
from ssb.radio_server.dsp import Receiver
from ssb.radio_server.profiles import PROFILES, HEADER
FS=48000
ROOT=Path(__file__).resolve().parent
FIX=ROOT.parent/'full-chain-wrr-fixtures'
SNRS=(-10,-5,0,5,10)
WEIGHTS=dict(zip(SNRS,(.05,.325,.325,.2,.1)))
ARMS=('raw','cf','dpdf','cf_qso','dpdf_qso','contest_cf','contest_dpdf')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def rms(x):return np.sqrt(np.mean(np.square(x,dtype=np.float64)))
def resample(x,sr):return sg.resample_poly(x,FS//__import__('math').gcd(FS,sr),sr//__import__('math').gcd(FS,sr))
def bp(x):return sg.sosfilt(sg.butter(4,(300,2900),fs=FS,btype='bandpass',output='sos'),x)
def read(p):
    x,sr=sf.read(p,dtype='float32');return resample(x,sr)
def words(s):return re.findall(r"[a-z0-9]+(?:'[a-z]+)?",s.lower())
def edits(a,b):
    # S,D,I with deterministic diagonal-first optimal traceback.
    a,b=words(a),words(b); n,m=len(a),len(b)
    d=np.zeros((n+1,m+1),int);d[:,0]=np.arange(n+1);d[0]=np.arange(m+1)
    for i in range(1,n+1):
        for j in range(1,m+1):d[i,j]=min(d[i-1,j-1]+(a[i-1]!=b[j-1]),d[i-1,j]+1,d[i,j-1]+1)
    i,j=n,m;s=de=ins=0
    while i or j:
        if i and j and d[i,j]==d[i-1,j-1]+(a[i-1]!=b[j-1]):
            s+=a[i-1]!=b[j-1];i-=1;j-=1
        elif i and d[i,j]==d[i-1,j]+1:de+=1;i-=1
        else:ins+=1;j-=1
    return dict(n=n,s=s,d=de,i=ins,correct=n-s-de)
def wait_work(worker):
    if worker is None:return
    end=time.monotonic()+3
    while True:
        st=worker.state()
        if st.get('error'):raise RuntimeError(st['error'])
        if not st.get('pending',st.get('queued',0)):return
        if time.monotonic()>end:raise TimeoutError(str(st))
        time.sleep(.0003)
def execute(arm,noise,x,onset,offset,vad,df):
    contest=arm.startswith('contest');mode='contest' if contest else 'normal'
    if arm=='raw':
        cap=Capture(PROFILES[mode],Receiver('if',12000,'lsb')); p=None
    else:
        # Existing level-4 conventional ladder; QSO evidence settings independent.
        cfg=dict(solar=noise=='solar',furnace=noise=='furnace',
                 params=dict(band_low=250,band_high=2950,enable_bandpass=True,
                  enable_blanker=True,blanker_mode='classic',enable_notch=noise!='gaussian',
                  notch=.7,enable_nr=True,chain_order=['mask','spectral','multi'],
                  chain_enabled=dict(mask=True,spectral=True,multi=True),
                  chain_strength=dict(mask=.25,spectral=.5,multi=.1),nr=.5,
                  level_match=True,lufs_target=True,gain=1.,vad_mode='off'))
        if 'qso' in arm:cfg['qso']=dict(vad_path=str(vad),dpdf_path=str(df))
        elif not contest:cfg['vad']=dict(mode='cnn_gru',model_path=str(vad))
        p=ControlledPipeline(Receiver('if',12000,'lsb'),mode,'dpdfnet' if 'dpdf' in arm else 'conventional',cfg)
        cap=Capture(PROFILES[mode],p)
    buf=[];locks=[];meter=None;lag=[]
    try:
        # Drive actual Capture packet handler, IF receiver, Node front/CF or
        # production DPDF, independent worker analysis and output worklet.
        # Backpressure only in this offline experiment: no deadline claims.
        step=256 if contest else 512
        for j in range(0,len(x),step):
            packet=HEADER.pack(j//step,0,time.monotonic_ns(),0)+x[j:j+step].astype('<f4').tobytes()
            buf.append(np.frombuffer(cap.process_packet(packet),dtype='<f4',offset=HEADER.size))
            if p:
                d=p.legacy
                if d.analysis:
                    # Wait until the submitted block is processed, not merely dequeued.
                    target=j//step+1;end=time.monotonic()+3
                    while d.analysis.state()['completed']<target:
                        st=d.analysis.state()
                        if st['error'] or st['dropped'] or time.monotonic()>end:raise RuntimeError('tracker '+str(st))
                        time.sleep(.0003)
                if d.qso_bridge:wait_work(d.qso_bridge.worker)
                if d.vad:
                    # VAD packets are 100ms; await only newly submitted packet.
                    # completion lag < one packet; next sample block follows.
                    expected=(j+len(x[j:j+step]))//4800
                    end=time.monotonic()+3
                    while d.vad.state()['completed']<expected:
                        st=d.vad.state()
                        if st['error'] or st['dropped'] or time.monotonic()>end:raise RuntimeError('vad '+str(st))
                        time.sleep(.0003)
                if j<=onset and d.tracker_status:
                    tr=d.tracker_status; det=tr['detectors'].get(noise,{})
                    if noise=='solar' and det.get('mode')=='locked':locks.append(j)
                    elif noise=='furnace' and tr['lines']>0:locks.append(j)
                if d.monitor and 'alignment_ms' in d.monitor and onset<=j<=offset:lag.append(float(d.monitor['alignment_ms']))
        y=np.concatenate(buf); diag={}
        if p:
            d=p.legacy;meter=d.output_meter or {};diag=dict(delay_ms=d.delay_ms,monitor=d.monitor,output=meter,
                tracker=d.tracker_status,tracking=d.analysis.state() if d.analysis else None,
                vad=d.vad.state() if d.vad else None,qso=d.qso_bridge.worker.state() if d.qso_bridge else None)
            # Reference IF delay is common. DPDF signal delay = scheduling buffer
            # plus measured adaptive correlation lag (not just queue duration).
            delay=int(round(d.delay_ms*48))
            if 'dpdf' in arm:delay+=int(round((np.median(lag) if lag else 55.292)*48))
        else:delay=0
        diag.update(first_active_s=locks[0]/FS if locks else None,active_at_onset=bool(locks and locks[-1]>=onset-512),alignment_median_ms=float(np.median(lag)) if lag else None,score_delay_samples=delay)
        # Fixed 0.25s lead and 0.50s tail around full reference utterance;
        # padded tail processed through same stateful chain, no reset.
        a=max(0,onset+delay-int(.25*FS));z=offset+delay+int(.5*FS)
        assert z<=len(y),(arm,z,len(y))
        seg=y[a:z];diag['score_rms_dbfs']=float(20*np.log10(max(rms(seg),1e-12)))
        diag['peak']=float(np.max(abs(seg)))
        if meter.get('qso_failed') or meter.get('qso_missing_frames',0) or meter.get('qso_rejected_frames',0):
            diag['qso_evidence_fault']=True
        return seg,diag
    finally:
        if p:p.close()
def main():
    a=argparse.ArgumentParser();a.add_argument('--noise',required=True);a.add_argument('--speaker',type=int,required=True);a.add_argument('--out',required=True);a.add_argument('--arms',nargs='+',default=ARMS);a=a.parse_args()
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    for f,digest in json.loads((FIX/'sha256.json').read_text()).items():assert sha(FIX/f)==digest,f
    v=FIX/'vad_v7_cnn_gru.pt';df=Path(os.environ['QSO_DF']);asrpath=Path(os.environ['ASR_PATH'])
    assert sha(df)=='6218f1dbd6e4bac5768c63b7d899fe7b84b3788f2a35c4e246d4ab0946165c5d'
    assert sha(asrpath/'model.bin')=='2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef'
    model=WhisperModel(str(asrpath),device='cpu',compute_type='int8',cpu_threads=2,num_workers=1)
    info=json.loads((FIX/'speech.json').read_text())[a.speaker];clean=bp(read(FIX/(info['id']+'.flac')));clean=clean*.05/rms(clean)
    onset=10*FS;offset=onset+len(clean)
    total=int(np.ceil((offset+2*FS)/512))*512
    if a.noise=='gaussian':n=bp(np.random.default_rng(1923+a.speaker).normal(size=total))
    else:n=bp(read(FIX/(a.noise+'.flac')));assert len(n)>=total,(len(n),total);n=n[:total]
    t=np.arange(total)/FS;carrier=np.exp(2j*np.pi*12000*t)
    for snr in SNRS:
        noise=n*.05*10**(-snr/20)/rms(n[onset:offset]);mix=noise.copy();mix[onset:offset]+=clean
        # Maintain same fixed per-mixture amplitude in each arm; avoid ADC clipping.
        analytic=sg.hilbert(mix);x=np.real(np.conj(analytic)*carrier).astype('<f4')
        if np.max(abs(x))>.92:x*=.92/np.max(abs(x))
        for arm in a.arms:
            row=dict(noise=a.noise,speaker=info['speaker'],id=info['id'],snr=snr,arm=arm,reference=info['text'],input_sha256=hashlib.sha256(x.tobytes()).hexdigest())
            try:
                seg,diag=execute(arm,a.noise,x,onset,offset,v,df)
                audio=sg.resample_poly(seg,1,3).astype('float32')
                st,_=model.transcribe(audio,language='en',beam_size=1,condition_on_previous_text=False,vad_filter=False,temperature=0)
                hyp=' '.join(s.text.strip() for s in st)
                row.update(hypothesis=hyp,**edits(info['text'],hyp),diag=diag)
            except Exception as exc:row['error']=repr(exc)
            with (out/'rows.jsonl').open('a') as f:f.write(json.dumps(row,default=lambda x:x.item() if isinstance(x,np.generic) else str(x))+'\n')
            print(json.dumps({k:row[k] for k in ['noise','speaker','snr','arm','correct','n','error'] if k in row}),flush=True)
if __name__=='__main__':main()
