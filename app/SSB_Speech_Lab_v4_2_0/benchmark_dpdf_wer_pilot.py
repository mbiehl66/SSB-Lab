"""Paired exact-checkpoint ASR screening, no VAD; fixed timing and noise seed."""
import argparse, hashlib, io, json, re, tarfile
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly, butter, sosfilt
from faster_whisper import WhisperModel
from ssb.radio_server.legacy import LegacyDSP
from benchmark_dpdf_latency import PRODUCTION_BLOB

IDS=['1272-128104-0003','1462-170138-0006','1673-143396-0002','174-168635-0005']
CASES=[('raw',0,0,0),('contest_baseline',20,30,256),('contest_10ms',10,16,256),('normal_baseline',20,50,512),('normal_10ms',10,25,512)]
LAG=2654

def words(s):
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?",s.lower())

def distance(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        cur=[i]
        for j,y in enumerate(b,1):cur.append(min(prev[j]+1,cur[-1]+1,prev[j-1]+(x!=y)))
        prev=cur
    return prev[-1]

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('archive');p.add_argument('model');p.add_argument('whisper');p.add_argument('--out',default='wer_pilot.jsonl');p.add_argument('--speaker-index',type=int,required=True,choices=range(4));p.add_argument('--snr',type=int,required=True,choices=(-10,-5,0,5));a=p.parse_args()
    weights=Path(a.model).read_bytes();assert hashlib.sha1(f'blob {len(weights)}\0'.encode()+weights).hexdigest()==PRODUCTION_BLOB
    ident=IDS[a.speaker_index];speaker,chapter,_=ident.split('-');prefix=f'LibriSpeech/dev-clean/{speaker}/{chapter}/'
    with tarfile.open(a.archive) as tar:
        ref=next(line.split(' ',1)[1] for line in tar.extractfile(prefix+speaker+'-'+chapter+'.trans.txt').read().decode().splitlines() if line.startswith(ident+' '))
        x,sr=sf.read(io.BytesIO(tar.extractfile(prefix+ident+'.flac').read()),dtype='float32')
    assert sr==16000 and x.ndim==1
    filt=butter(4,[250,2950],btype='bandpass',fs=48000,output='sos')
    speech=sosfilt(filt,resample_poly(x,3,1)).astype('<f4');speech*=.08/np.sqrt(np.mean(speech**2))
    pre=96000;post=24000;length=pre+len(speech)+post
    noise=sosfilt(filt,np.random.default_rng(20261124+a.speaker_index).normal(size=length)).astype('<f4')
    noise*=.08*10**(-a.snr/20)/np.sqrt(np.mean(noise[pre:pre+len(speech)]**2))
    mix=noise.copy();mix[pre:pre+len(speech)]+=speech
    model=WhisperModel(a.whisper,device='cpu',compute_type='int8',cpu_threads=3,num_workers=1)
    for name,ms,buffer,block in CASES:
        if name=='raw':y=mix[pre:pre+len(speech)]
        else:
            cfg=dict(dpdf_path=a.model,dpdf_profile='dpdfnet8',dpdf_packet_ms=ms,dpdf_buffer_ms=buffer,dpdf_lag_samples=LAG,params=dict(enable_bandpass=True,enable_blanker=True,enable_notch=False),output={})
            d=LegacyDSP('dpdfnet',name.startswith('contest'),cfg)
            try:
                z=np.pad(mix,(0,(-len(mix))%block));out=np.concatenate([d.process(z[i:i+block]) for i in range(0,len(z),block)])
                delay=LAG+48*buffer;y=out[pre+delay:pre+delay+len(speech)]
                assert len(y)==len(speech) and np.isfinite(y).all()
                assert d.monitor['missingSamples']==0 and d.monitor['latePackets']==0
            finally:d.close()
        seg,_=model.transcribe(resample_poly(y,1,3).astype('float32'),language='en',beam_size=1,temperature=0,vad_filter=False,condition_on_previous_text=False,without_timestamps=True,max_new_tokens=128)
        hyp=' '.join(s.text.strip() for s in seg);n=len(words(ref));e=distance(words(ref),words(hyp));r=dict(id=ident,snr=a.snr,case=name,reference=ref,hypothesis=hyp,words=n,errors=e,wer=e/n,seconds=len(speech)/48000)
        with open(a.out,'a') as f:f.write(json.dumps(r)+'\n')
        print(ident,a.snr,name,e,n,flush=True)
if __name__=='__main__':main()
