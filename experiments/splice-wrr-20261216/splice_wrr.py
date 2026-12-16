"""Equal-time-loss output splices after continuous native-rate DPDF inference.
Offline simulation: no new playback delay is modeled; candidate audio must
already be in the backlog. This is not a real-time scheduler benchmark.
"""
import argparse, csv, hashlib, importlib.util, io, json, os, re, time, zipfile
from pathlib import Path
os.environ['ORT_DISABLE_TELEMETRY']='1'
import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt
from faster_whisper import WhisperModel

ROOT=Path(__file__).resolve().parent
ENV=ROOT/'experiment_env'
SOURCE=ENV/'source/SSB_Speech_Lab_v4_2_0/ssb/suppression/neural'
spec=importlib.util.spec_from_file_location('dpdf_native',SOURCE/'dpdf_native.py')
native=importlib.util.module_from_spec(spec); spec.loader.exec_module(native)
SR=16000
WEIGHTS={-10:.1,-5:.325,0:.325,5:.2,10:.05}
MODELS={'dpdf2':'dpdfnet2_highrange_step25.onnx','dpdf8':'dpdfnet8_ssb_step1000.onnx'}
METHODS=('none','fixed','speech','aligned','combined')

def words(s):
    return re.findall(r"[A-Z0-9]+(?:'[A-Z0-9]+)?",s.upper())

def counts(ref,hyp):
    a,b=words(ref),words(hyp)
    prev=[(j,0,0,j) for j in range(len(b)+1)]
    for i,x in enumerate(a,1):
        cur=[(i,0,i,0)]
        for j,y in enumerate(b,1):
            if x==y: cur.append(prev[j-1]); continue
            e,s,d,k=prev[j-1]; sub=(e+1,s+1,d,k)
            e,s,d,k=prev[j]; delete=(e+1,s,d+1,k)
            e,s,d,k=cur[j-1]; insert=(e+1,s,d,k+1)
            cur.append(min((sub,delete,insert),key=lambda t:t[0]))
        prev=cur
    _,s,d,i=prev[-1]
    return dict(N=len(a),S=s,D=d,I=i)

def splice(x,method,ms,period_ms=500):
    if method=='none': return x.copy(),0
    L=round(SR*ms/1000); W=80  # 5 ms overlap, contained within the removed duration
    period=round(SR*period_ms/1000); span=1280  # 80 ms queued search region
    chunks=[]; last=0; events=0
    fade=np.linspace(0,1,W,dtype=np.float32)
    for p in range(SR//4,len(x)-span-L-W,period):
        q=p+(span-L)//2
        if method in ('speech','combined'):
            candidates=np.arange(p,p+span-L-W+1,160)
            # Only observed output is used. Minimize energy on both splice sides.
            q=int(min(candidates,key=lambda j:float(np.dot(x[j:j+L+W],x[j:j+L+W]))))
        if method in ('aligned','combined'):
            lo=max(p,q-32); hi=min(p+span-L-W,q+32)
            def corr(j):
                a=x[j:j+W]; b=x[j+L:j+L+W]
                return float(np.dot(a,b)/(np.sqrt(np.dot(a,a)*np.dot(b,b))+1e-12))
            q=max(range(lo,hi+1,2),key=corr)
            chunks.extend((x[last:q],x[q:q+W]*(1-fade)+x[q+L:q+L+W]*fade))
            last=q+L+W
        else:
            chunks.append(x[last:q]);last=q+L
        events+=1
    chunks.append(x[last:])
    y=np.concatenate(chunks)
    assert len(y)==len(x)-events*L
    return y,events

def choose(z,split,n):
    base='SSB_LibriSpeech_FLAC_75s/'
    manifest=list(csv.DictReader(io.TextIOWrapper(z.open(base+'manifest.csv'))))
    bounds=list(csv.DictReader(io.TextIOWrapper(z.open(base+'utterance_boundaries.csv'))))
    by={}
    for b in bounds:
        if b['scored']=='1': by.setdefault(b['clip_id'],[]).append(b)
    excluded=set()
    if split=='test':
        # Previous proxy experiment used first eight test files in archive order.
        first=[s for s in z.namelist() if '/test/' in s and s.endswith('.flac')][:8]
        excluded={r['speaker_id'] for r in manifest if base+r['relative_path'] in first} | {'121','1221','1284','1995'}
    candidates=sorted((r for r in manifest if r['split']==split and base+r['relative_path'] in set(z.namelist()) and r['speaker_id'] not in excluded and len(by.get(r['clip_id'],[]))>=2),key=lambda r:hashlib.sha256(('splice-wrr-v1:'+r['clip_id']).encode()).hexdigest())
    out=[]; speakers=set()
    for r in candidates:
        if r['speaker_id'] in speakers: continue
        bs=by[r['clip_id']][:2]
        if float(bs[-1]['end_s'])-float(bs[0]['start_s'])<8: continue
        out.append((r,bs)); speakers.add(r['speaker_id'])
        if len(out)==n: break
    return out

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--split',choices=['dev','test'],default='dev');ap.add_argument('--n',type=int,default=4);ap.add_argument('--ms',type=int,default=20);ap.add_argument('--out',required=True);ap.add_argument('--models',default='dpdf2,dpdf8');ap.add_argument('--snrs',default='-10,-5,0,5,10');args=ap.parse_args()
    z=zipfile.ZipFile(ROOT/'project_sources/01-SSB_LibriSpeech_FLAC_part_04.zip')
    cases=choose(z,args.split,args.n)
    print('Cases',[(r['clip_id'],round(float(b[-1]['end_s'])-float(b[0]['start_s']),2)) for r,b in cases],flush=True)
    asr=WhisperModel(str(ENV/'model'),device='cpu',compute_type='int8',cpu_threads=1,num_workers=1,local_files_only=True)
    band=butter(4,[300,2700],fs=SR,btype='bandpass',output='sos')
    snrs=[int(s) for s in args.snrs.split(',')]; models=args.models.split(',')
    t=time.monotonic()
    with open(args.out,'w') as out:
      for model in models:
        stream=native.NativeStream(SOURCE/'models'/MODELS[model],SR)
        try:
          for r,bs in cases:
            raw,fs=sf.read(io.BytesIO(z.read('SSB_LibriSpeech_FLAC_75s/'+r['relative_path'])),dtype='float32')
            assert fs==SR and raw.ndim==1
            clean=sosfilt(band,raw).astype('float32')
            seed=int.from_bytes(hashlib.sha256(r['clip_id'].encode()).digest()[:8],'little')
            noise=sosfilt(band,np.random.default_rng(seed).standard_normal(len(clean))).astype('float32')
            clean*=.05/max(float(np.sqrt(np.mean(clean**2))),1e-9)
            noise*=float(np.sqrt(np.mean(clean**2)/np.mean(noise**2)))
            # One common gain for all SNRs of this clip.
            gain=min(1.,.95/max(float(np.max(np.abs(clean+noise*10**(-s/20)))) for s in snrs))
            a=round(float(bs[0]['start_s'])*SR); b=round(float(bs[-1]['end_s'])*SR)
            ref=' '.join(v['reference_text'] for v in bs)
            for snr in snrs:
              stream.reset()
              mix=(gain*(clean+noise*10**(-snr/20))).astype('float32')
              enhanced=stream.process(np.r_[mix,np.zeros(320,dtype='float32')])[:len(mix)]
              assert len(enhanced)==len(mix) and np.isfinite(enhanced).all()
              segment=enhanced[a:b]
              for method in METHODS:
                y,events=splice(segment,method,args.ms)
                segs,info=asr.transcribe(y,language='en',beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False)
                hyp=' '.join(s.text.strip() for s in segs)
                row=dict(model=model,clip=r['clip_id'],speaker=r['speaker_id'],snr=snr,method=method,delete_ms=0 if method=='none' else args.ms,events=events,reference=ref,hypothesis=hyp,**counts(ref,hyp))
                out.write(json.dumps(row)+'\n');out.flush()
              print(model,r['clip_id'],snr,'elapsed',round(time.monotonic()-t,1),flush=True)
        finally: stream.close()

if __name__=='__main__': main()
