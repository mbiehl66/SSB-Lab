"""Paired test-clean evaluation; save each completed matched condition."""
import argparse, hashlib, json
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly, butter, sosfilt
from benchmark_dpdf_wer_pilot import words, distance, CASES, LAG
from benchmark_dpdf_latency import PRODUCTION_BLOB
from ssb.radio_server.legacy import LegacyDSP
ASR=None

def run(task):
    global ASR
    from faster_whisper import WhisperModel
    path,ref,index,snr,kind,noise_file,model,whisper,out=task
    ident=Path(path).stem; target=Path(out)/f'{ident}_{kind}_{snr}.json'
    if target.exists():return str(target)
    if ASR is None:ASR=WhisperModel(whisper,device='cpu',compute_type='int8',cpu_threads=1,num_workers=1)
    x,sr=sf.read(path,dtype='float32');assert sr==16000 and x.ndim==1
    filt=butter(4,[250,2950],btype='bandpass',fs=48000,output='sos')
    speech=sosfilt(filt,resample_poly(x,3,1)).astype('<f4');speech*=.08/np.sqrt(np.mean(speech**2))
    pre=96000;post=24000;length=pre+len(speech)+post
    rng=np.random.default_rng(20261124+index)
    if kind=='gaussian':n=rng.normal(size=length);offset=None
    else:
        raw=np.fromfile(noise_file,dtype='<f4');assert len(raw)>=length
        offset=int(rng.integers(0,len(raw)-length+1));n=raw[offset:offset+length].astype('float64')
    noise=sosfilt(filt,n).astype('<f4');noise*=.08*10**(-snr/20)/np.sqrt(np.mean(noise[pre:pre+len(speech)]**2))
    mix=noise.copy();mix[pre:pre+len(speech)]+=speech
    results=[]
    for name,ms,buffer,block in CASES:
        if name=='raw':y=mix[pre:pre+len(speech)]
        else:
            cfg=dict(dpdf_path=model,dpdf_profile='dpdfnet8',dpdf_packet_ms=ms,dpdf_buffer_ms=buffer,dpdf_lag_samples=LAG,params=dict(enable_bandpass=True,enable_blanker=True,enable_notch=False),output={})
            d=LegacyDSP('dpdfnet',name.startswith('contest'),cfg)
            try:
                z=np.pad(mix,(0,(-len(mix))%block));audio=np.concatenate([d.process(z[i:i+block]) for i in range(0,len(z),block)])
                delay=LAG+48*buffer;y=audio[pre+delay:pre+delay+len(speech)]
                assert len(y)==len(speech) and np.isfinite(y).all()
                assert d.monitor['missingSamples']==0 and d.monitor['latePackets']==0
            finally:d.close()
        seg,_=ASR.transcribe(resample_poly(y,1,3).astype('float32'),language='en',beam_size=1,temperature=0,vad_filter=False,condition_on_previous_text=False,without_timestamps=True,max_new_tokens=128)
        hyp=' '.join(s.text.strip() for s in seg);nw=len(words(ref));e=distance(words(ref),words(hyp))
        results.append(dict(id=ident,speaker=ident.split('-')[0],snr=snr,noise=kind,case=name,reference=ref,hypothesis=hyp,words=nw,errors=e,wer=e/nw,seconds=len(speech)/48000,noise_offset=offset,noise_file=Path(noise_file).name if noise_file else None,mixture_sha256=hashlib.sha256(mix.tobytes()).hexdigest()))
    tmp=target.with_suffix('.tmp');tmp.write_text(json.dumps(results,indent=2)+'\n');tmp.replace(target)
    return str(target)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('test_clean');p.add_argument('model');p.add_argument('whisper');p.add_argument('furnace');p.add_argument('solar');p.add_argument('--out',required=True);p.add_argument('--speakers',type=int,default=8);p.add_argument('--workers',type=int,default=4);a=p.parse_args()
    weights=Path(a.model).read_bytes();assert hashlib.sha1(f'blob {len(weights)}\0'.encode()+weights).hexdigest()==PRODUCTION_BLOB
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True);chosen=[]
    for speaker in sorted(Path(a.test_clean).iterdir()):
        if not speaker.is_dir():continue
        for path in sorted(speaker.glob('*/*.flac')):
            duration=sf.info(path).duration
            if not 4<=duration<=6:continue
            ident=path.stem;prefix='-'.join(ident.split('-')[:2]);trans=path.parent/(prefix+'.trans.txt')
            ref=next(l.split(' ',1)[1] for l in trans.read_text().splitlines() if l.startswith(ident+' '))
            if len(words(ref))<10:continue
            chosen.append((str(path),ref,duration));break
        if len(chosen)>=a.speakers:break
    assert len(chosen)==a.speakers
    manifest=dict(model_blob=PRODUCTION_BLOB,model_sha256=hashlib.sha256(weights).hexdigest(),asr_model_sha256=hashlib.sha256((Path(a.whisper)/'model.bin').read_bytes()).hexdigest(),speakers=[dict(id=Path(path).stem,reference=ref,seconds=d) for path,ref,d in chosen],snrs=[-10,-5,0,5,10],noise_sources={k:dict(file=Path(v).name,sha256=hashlib.sha256(Path(v).read_bytes()).hexdigest()) for k,v in [('furnace',a.furnace),('solar',a.solar)]},cases=CASES)
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    tasks=[(path,ref,i,snr,kind,file,a.model,a.whisper,str(out)) for kind,file in [('gaussian',None),('furnace',a.furnace),('solar',a.solar)] for i,(path,ref,_) in enumerate(chosen) for snr in (-10,-5,0,5,10)]
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        jobs=[ex.submit(run,t) for t in tasks]
        for j in as_completed(jobs):print(j.result(),flush=True)
if __name__=='__main__':main()
