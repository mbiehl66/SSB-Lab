#!/usr/bin/env python3
"""Matched regular-HF-noise WER experiment, reproducible with supplied project assets.

Data: LibriSpeech dev-clean English, initial speech-free portion of the supplied
40-m French recording as captured atmospheric/inter-call background, exact SNR
per 32-43 s mixture, 10 s speech+noise model warm-up. This is NOT a live-QSO WER test.

DPDF noise ceiling: magnitude-only post-model spectral floor (no wet/dry mix),
with model phase preserved and input/output delay explicitly aligned. This
experimental floor is not claimed to equal a built-in model setting.
"""
from __future__ import annotations
import argparse,csv,json,os,re,sys,time,glob
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy import signal
ROOT=Path(__file__).resolve().parent
ASSETS=Path(os.environ.get('SSB_BENCHMARK_ASSETS','/mnt/data/ssb_regular_noise'))
APP=ASSETS/'app'/'SSB_Speech_Lab_v4_2_0'
sys.path.insert(0,str(APP))
from broadband_chain import run_chain
from dsp import bandpass,impulse_blank
from faster_whisper import WhisperModel
import dpdfnet

FS=16000
HOP=160
PROFILE={
    '000':(0,0,0),
    'W02T10S20':(2,10,20),
    'W05T15S25':(5,15,25),
    'W05T15S50':(5,15,50),
    'W05T30S40':(5,30,40),
    'W05T30S65':(5,30,65),
    'W10T25S50':(10,25,50),
    'W00T15S30':(0,15,30),
    'W10T30S65':(10,30,65),
    'W05T35S70':(5,35,70),
}
ALL_SNR=[-10,-5,0,5]
MODEL=os.environ.get('SSB_DPDF_MODEL','/mnt/data/dpdfnet2_8khz(1).onnx')
LIB=str(ASSETS/'data'/'LibriSpeech'/'dev-clean')
NOISE=str(ASSETS/'radio'/'HAM 40m French radio 2021-11-28 7105.0kHz.wav by klankbeeld.mp3')
WHISPER=str(ASSETS/'whisper')


def norm(s):
    return re.findall(r"[A-Z0-9]+(?:'[A-Z0-9]+)?",s.upper())


def edit_errors(ref,hyp):
    a=norm(ref);b=norm(hyp)
    old=list(range(len(b)+1))
    for i,word in enumerate(a):
        new=[i+1]+[0]*len(b)
        for j,test in enumerate(b):
            new[j+1]=min(old[j+1]+1,new[j]+1,old[j]+(word!=test))
        old=new
    return old[-1],len(a),len(b)


def _read_flac(id):
    path=next(Path(LIB).glob(f'{id.split("-")[0]}/**/{id}.flac'))
    audio,sr=sf.read(str(path),dtype='float32')
    assert sr==FS
    txt=path.with_name('-'.join(id.split('-')[:2])+'.trans.txt').read_text()
    ref=dict(l.split(' ',1) for l in txt.splitlines() if ' ' in l)[id]
    return audio,ref,str(path)


def load_noise():
    # ffmpeg transcodes MP3 mono to 16 kHz and preserves original recording.
    import subprocess
    proc=subprocess.run(['ffmpeg','-hide_banner','-nostats','-v','error',
             '-i',NOISE,'-t','7.5','-ac','1','-ar',str(FS),'-f','f32le','-'],
             capture_output=True,check=True)
    arr=np.frombuffer(proc.stdout,dtype='<f4').copy()
    if len(arr)<FS*6:raise RuntimeError('Unexpected short HF noise segment')
    # A phase-continuous transition: concatenate reversed copies alternately
    # rather than looping sharply. Applied consistently to every candidate.
    template=np.r_[arr,arr[::-1]]
    template=bandpass(template-np.mean(template),FS,250,2950,4) # set input SNR in a common SSB passband
    return template


def clip(id,noise,snr):
    target,ref,path=_read_flac(id)
    sp=id.split('-')[0]
    chapter=id.split('-')[1]
    others=list(Path(LIB).glob(f'{sp}/{chapter}/{sp}-{chapter}-*.flac'))
    others=sorted(p for p in others if p.stem!=id)
    warm=None
    for alt in others:
        yy,_=sf.read(str(alt),dtype='float32')
        if len(yy)>=10*FS:
            warm=yy[:10*FS];break
    if warm is None: raise RuntimeError('No 10 second preceding speech segment found')
    clean=bandpass(np.r_[warm,target].astype('float32'),FS,250,2950,4)  # simulate SSB speech bandwidth BEFORE mixing
    # Use deterministic independent rotation from the speaker/utterance ID.
    offset=int(sum(ord(c) for c in id)*131)%len(noise)
    ns=np.resize(np.roll(noise,offset),len(clean)).astype('float32')
    # Measured aggregate RMS; a common offset for the matched comparisons.
    crms=np.sqrt(np.mean(clean.astype('float64')**2))
    nrms=np.sqrt(np.mean(ns.astype('float64')**2))
    ns*=crms/max(nrms,1e-12)*10**(-snr/20)
    mixed=(clean+ns).astype('float32')
    return mixed,clean,ns,ref,10.0,path


def front_end(x):
    b,num=impulse_blank(x,FS,11.0,2.0)
    return bandpass(b,FS,250,2950,4)


def conventional(x,profile):
    w,t,s=PROFILE[profile]
    if not (w or t or s):return x.copy()
    return run_chain(x,FS,['multi','mask','spectral'],
       {'multi':w>0,'mask':t>0,'spectral':s>0},
       {'multi':w/100,'mask':t/100,'spectral':s/100})


def dpdf(x):
    model=dpdfnet.StreamEnhancer(model="dpdfnet2_8khz", onnx_path=MODEL)
    # Same packetization across profiles; model state remains continuous.
    pieces=[]
    for start in range(0,len(x),FS//10):
        pieces.append(model.process(np.asarray(x[start:start+FS//10],np.float32),sample_rate=FS))
    y=np.concatenate(pieces)
    if len(y)>len(x):y=y[:len(x)]
    return np.pad(y,(0,len(x)-len(y))).astype('float32')


def find_delay(x,y,limit=FS//10):
    # Use the warm-up region to estimate a positive delay of model output
    # relative to input. Do not use oracle clean speech for alignment.
    a=np.asarray(x[FS:9*FS],np.float64)
    b=np.asarray(y[FS:9*FS],np.float64)
    # Cross-correlation convention: correlate(y,x)[d]>0 means y lags x by d
    v=signal.correlate(b,a,mode='full',method='fft')
    lags=signal.correlation_lags(len(b),len(a),mode='full')
    valid=(lags>=0)&(lags<=limit)
    return int(lags[valid][np.argmax(v[valid])])


def align(y,delay):
    if not delay:return y.copy()
    return np.r_[y[delay:],np.zeros(delay,np.float32)].astype('float32')


def spectral_floor(x,y,cap_db):
    # Inputs MUST be time-aligned before comparing their complex STFTs.
    # Bound magnitude suppression but preserve enhanced signal phase.
    N=512;H=128
    _,_,X=signal.stft(x,FS,nperseg=N,noverlap=N-H,boundary='zeros')
    _,_,Y=signal.stft(y,FS,nperseg=N,noverlap=N-H,boundary='zeros')
    floor=10**(-cap_db/20)
    magnitude=np.maximum(np.abs(Y),floor*np.abs(X))
    capped=(magnitude*np.exp(1j*np.angle(Y))).astype('complex64')
    _,z=signal.istft(capped,FS,nperseg=N,noverlap=N-H,boundary=True)
    return np.pad(z[:len(x)],(0,max(0,len(x)-len(z)))).astype('float32')


def recognize(model,audio):
    segments,_=model.transcribe(audio,language='en',beam_size=1,
         vad_filter=False,condition_on_previous_text=False,
         without_timestamps=True,temperature=0,max_new_tokens=128)
    return ' '.join(s.text.strip() for s in segments).strip()


def run_one(model,case_id,snr,profile,kind,cap=None):
    global NBUF
    audio=NBUF[(case_id,snr)]
    mixed,clean,ns,ref,skip,path=audio
    f=NBUF[(case_id,snr,'front')]
    if kind=='raw':z=mixed
    elif kind=='front':z=f
    elif kind=='conv':z=conventional(f,profile)
    elif kind in ('dpdf','dpdf_cap','dpdfraw','dpdfraw_cap'):
        baseline=mixed if kind.startswith('dpdfraw') else conventional(f,profile)
        cache_key=(case_id,snr,profile,'raw' if kind.startswith('dpdfraw') else 'front','enhanced')
        if cache_key not in NBUF:
            raw_y=dpdf(baseline)
            delay=find_delay(baseline,raw_y)
            NBUF[cache_key]=(align(raw_y,delay),delay)
        y,d=NBUF[cache_key]
        z=y if kind in ('dpdf','dpdfraw') else spectral_floor(baseline,y,cap)
    else:raise ValueError(kind)
    # Score only the held-out-from-warmup target utterance.
    scored=z[int(skip*FS):]
    predicted=recognize(model,scored)
    errors,words,hypwords=edit_errors(ref,predicted)
    # Speech-aware quality surrogate: waveform distortion relative to known clean.
    # SI-SDR: projection onto clean, residual energy (cannot be measured in live).
    target=clean[int(skip*FS):].astype(np.float64)
    yy=scored[:len(target)].astype(np.float64)
    target-=target.mean(); yy-=yy.mean()
    alpha=np.dot(yy,target)/(np.dot(target,target)+1e-12)
    residue=yy-alpha*target
    si_sdr=float(10*np.log10((np.sum((alpha*target)**2)+1e-12)/(np.sum(residue**2)+1e-12)))
    result={'id':case_id,'snr':snr,'profile':profile,'kind':kind,'cap_db':cap or '',
       'errors':errors,'nwords':words,'wer_pct':round(errors/words*100,3),
       'si_sdr_db':round(si_sdr,3),'delay_samples':d if kind.startswith('dpdf') else '',
       'transcript':predicted,'reference':ref,'source_flac':path,
       'noise_file':NOISE,'warmup_sec':skip}
    return result,z

NBUF={}

def add_case(case_id,snr,noise):
    b=clip(case_id,noise,snr)
    NBUF[(case_id,snr)]=b
    NBUF[(case_id,snr,'front')]=front_end(b[0])


def run():
    global NOISE
    ap=argparse.ArgumentParser()
    ap.add_argument('--output',default=str(ROOT/'results.csv'))
    ap.add_argument('--noise-file',default=NOISE,help='Recorded, manually screened inter-call radio noise')
    ap.add_argument('--phase',choices=['conventional','hybrid','rawneural','validation'],default='conventional')
    ap.add_argument('--speakers',default='422,2902')
    ap.add_argument('--snrs',default='-10,-5,0,5')
    ap.add_argument('--profiles',default=None)
    ap.add_argument('--caps',default='20,25')
    ap.add_argument('--save-audio',action='store_true')
    args=ap.parse_args()
    NOISE=args.noise_file
    os.environ['OMP_NUM_THREADS']='2'
    noise=load_noise()
    profiles=list(PROFILE) if args.profiles is None else args.profiles.split(',')
    snrs=[int(s) for s in args.snrs.split(',')]
    caps=[float(s) for s in args.caps.split(',')]
    ids=[]
    for sp in args.speakers.split(','):
        allf=sorted((f for f in glob.glob(f'{LIB}/{sp}/**/{sp}-*.flac',recursive=True)
                     if 16 <= sf.info(f).duration <= 21),
                    key=lambda f:(abs(sf.info(f).duration-18.0),f))
        if not allf:raise RuntimeError(f'unknown speaker {sp}')
        ids.append(Path(allf[0]).stem)
    for case_id in ids:
        for snr in snrs:add_case(case_id,snr,noise)
    model=WhisperModel(WHISPER,device='cpu',compute_type='int8',cpu_threads=4)
    out=Path(args.output);out.parent.mkdir(parents=True,exist_ok=True);keys=['id','snr','profile','kind','cap_db','errors','nwords','wer_pct','si_sdr_db','delay_samples','transcript','reference','source_flac','noise_file','warmup_sec']
    existing=set()
    if out.exists():
        for row in csv.DictReader(out.open()):existing.add((row['id'],int(row['snr']),row['profile'],row['kind'],row['cap_db'],row['noise_file']))
    with out.open('a',newline='') as fh:
        wr=csv.DictWriter(fh,fieldnames=keys)
        if not out.stat().st_size:wr.writeheader()
        candidates=[]
        if args.phase=='rawneural':
            candidates=[('000','dpdfraw',None)]+[('000','dpdfraw_cap',c) for c in caps]
        elif args.phase=='conventional':
            candidates=[(p,'conv',None) for p in profiles]
            candidates=[('000','raw',None),('000','front',None)]+candidates
        else:
            candidates=[(p,'dpdf',None) for p in profiles]
            # Each suppression cap is applied to exactly the same raw model result
            # but each reruns DPDF for correctness; consider caching for speed.
            candidates +=[(p,'dpdf_cap',c) for p in profiles for c in caps]
        for case_id in ids:
            for snr in snrs:
                for profile,kind,cap in candidates:
                    ck=(case_id,snr,profile,kind,'' if cap is None else str(cap),NOISE)
                    if ck in existing:continue
                    t=time.monotonic()
                    result,z=run_one(model,case_id,snr,profile,kind,cap)
                    wr.writerow(result);fh.flush()
                    existing.add(ck)
                    print(f'{case_id} {snr:+} {profile:10} {kind:9} cap {str(cap):>4} WER {result["wer_pct"]:6.2f}% SDR {result["si_sdr_db"]:6.2f} time {time.monotonic()-t:5.1f}s',flush=True)
                    if args.save_audio:
                        sf.write(str(ROOT/f'{case_id}_{snr}_{profile}_{kind}_{cap}.wav'),z,FS)
if __name__=='__main__':run()