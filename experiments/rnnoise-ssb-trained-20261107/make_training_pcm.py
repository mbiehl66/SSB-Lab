#!/usr/bin/env python3
"""Create deterministic speaker-disjoint 48 kHz training PCM from supplied Opus corpus.
Noise is verified standalone environmental recording + generated bandpassed controls;
no copies of development or test clean speech appear in training.
"""
import zipfile, subprocess, io, json, hashlib, random
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfilt
ROOT=Path('/mnt/data'); OUT=ROOT/'rn_train_20261107'; OUT.mkdir(exist_ok=True)
RNG=random.Random(20261107)
archives=[ROOT/'SSB_train_opus_part_01.zip',ROOT/'SSB_train_opus_part_02.zip']
files={}
for zpath in archives:
    with zipfile.ZipFile(zpath) as z:
        for p in z.namelist(): files[p]=zpath
speakers=sorted(set(p.split('/')[1] for p in files)); RNG.shuffle(speakers)
training_speakers=set(speakers[:32]);validation_speakers=set(speakers[32:])
sos=butter(6,[280,3100],btype='bandpass',fs=48000,output='sos')
def decode(data):
    r=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-i','pipe:0','-f','s16le','-acodec','pcm_s16le','-ac','1','-ar','48000','pipe:1'], input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if r.returncode: raise RuntimeError(r.stderr.decode()[:1000])
    return np.frombuffer(r.stdout,dtype='<i2').astype(np.float32)/32768

def build_speech(name,sel,max_minutes):
    paths=[p for p in files if p.split('/')[1] in sel]; RNG.shuffle(paths)
    with open(OUT/(name+'_speech.pcm'),'wb') as out:
        tot=0;count=0;used=[]
        for path in paths:
            with zipfile.ZipFile(files[path]) as z: a=decode(z.read(path))
            if len(a)<0.3*48000:continue
            a=sosfilt(sos,a).astype(np.float32)
            if np.max(np.abs(a))>1e-8:a*=0.35/max(np.max(np.abs(a)),.35)
            # 300-900 ms gaps encourage explicit noise-to-phoneme transitions
            gap=np.zeros(int(48000*RNG.uniform(.3,.9)),dtype=np.int16)
            out.write(gap.astype('<i2').tobytes())
            out.write(np.rint(np.clip(a,-1,1)*32767).astype('<i2').tobytes())
            tot+=(len(a)+len(gap));count+=1;used.append(path)
            if tot>=max_minutes*60*48000: break
    print(name,'speakers',len(sel),'clips',count,'minutes',round(tot/48000/60,2),flush=True)
    return {'speaker_ids':sorted(sel),'clips':count,'samples':tot,'paths':used}

def build_noise():
    # source audio deliberately noise-only clips: solar and furnace. Each individual
    # source concatenated; repeated to exceed 20 s C training feature window.
    paths=['Solar noise 1a.mp4','Solar noise 2a.mp4','Furnace Noise 1.mp4','Furnace noise 2a.mp4']
    arr=[]
    for fn in paths:
        p=ROOT/fn
        q=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-i',str(p),'-f','s16le','-acodec','pcm_s16le','-ac','1','-ar','48000','pipe:1'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        if q.returncode:raise RuntimeError(q.stderr.decode())
        a=np.frombuffer(q.stdout,dtype='<i2').astype(np.float32)/32768
        if len(a)<48000:continue
        a=sosfilt(sos,a).astype(np.float32)
        amp=np.sqrt(np.mean(a*a))
        if amp>1e-8:a*=0.10/amp
        arr.append(np.clip(a,-1,1))
        print(fn,len(a)/48000,'seconds')
    # deterministic interleave of noise-only blocks, gaussian and colored synthetic controls
    rng=np.random.default_rng(20261107)
    total=0
    with open(OUT/'noise.pcm','wb') as out, open(OUT/'fg_noise.pcm','wb') as fgout:
        for i in range(130):
            if i%4==0:
                v=np.concatenate(arr)
            elif i%4==1:
                v=arr[(i//4)%len(arr)]
            else:
                v=rng.standard_normal(48000*20).astype(np.float32)
                v=sosfilt(sos,v).astype(np.float32)
                if i%4==3:v=sosfilt(butter(2,1800,btype='low',fs=48000,output='sos'),v)
                v*=.10/max(np.sqrt(np.mean(v*v)),1e-8)
            out.write(np.rint(np.clip(v,-1,1)*32767).astype('<i2').tobytes())
            # sparse band-limited clicks are additional noise only, never speech
            if i%3 == 0:
                f=np.zeros(len(v),np.float32)
                event=rng.integers(0,len(f),size=10)
                f[event]=rng.uniform(-.7,.7,len(event))
                from scipy.signal import lfilter
                f=lfilter(np.exp(-np.arange(75)/18)*np.cos(np.arange(75)*0.5),[1],f)
            else:
                f=np.zeros(len(v),np.float32)
            fgout.write(np.rint(np.clip(f,-1,1)*32767).astype('<i2').tobytes())
            total+=len(v)
    n=total

    return {'noise_sources':paths,'noise_samples':n}

def main():
    train=build_speech('train',training_speakers,33)
    val=build_speech('val',validation_speakers,9)
    noise=build_noise()
    j={'seed':20261107,'train':train,'validation':val,'noise':noise,'partition':'speaker-disjoint','sample_rate':48000,'audio_band_hz':[280,3100]}
    (OUT/'data_manifest.json').write_text(json.dumps(j,indent=2))
if __name__=='__main__':main()