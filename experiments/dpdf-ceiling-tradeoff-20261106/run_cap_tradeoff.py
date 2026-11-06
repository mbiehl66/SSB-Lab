#!/usr/bin/env python3
"""Prespecified pilot optimize post-model attenuation caps; speaker-disjoint validation.

Input: LibriSpeech dev-clean target speech + 10s same-speaker warmup, Gaussian
noise (two families) to the 2.7kHz SSB passband. No extra receiver front-end.
ASR WER (offline faster-whisper base.en) primary for SNR <=0.
Noise-only attenuation secondary; for SNR>0 select strongest suppression
with WER not exceeding raw WER+2pp on development set.
DPDF ceilings are experimental *post-model* STFT magnitude floors, not
model-internal params. 40ms model delay measured and removed first.
"""
import sys,tarfile,io,csv,json,hashlib,time,argparse,os
from pathlib import Path
import numpy as np, soundfile as sf
from scipy import signal
from faster_whisper import WhisperModel

ROOT=Path(__file__).resolve().parent
SRC=ROOT/'source'
DEP=Path(os.environ.get('SSB_TOOLS_PATH',ROOT/'deps'))
LIBRI_TAR=Path(os.environ.get('SSB_LIBRISPEECH_ARCHIVE','/mnt/data/dev-clean.tar.gz'))
DPDF_MODEL=Path(os.environ.get('SSB_DPDF_MODEL','/mnt/data/dpdfnet2_8khz(1).onnx'))
WHISPER_DIR=Path(os.environ.get('SSB_WHISPER_MODEL_DIR',str(DEP/'whisper_model')))
sys.path.insert(0,str(DEP))
from run_dpdf_asr import infer_dpdf,suppression_floor,edit_distance
from measure_cf import cf,si_sdr
FS=16000;START=12*FS
SPEAKERS={'development':['2412','2803','3000','3081'],
          'validation':['3170','3536','3752','3853']}
SNRS=[-5.0,0.0,5.0]
CAPS=[15,20,25,30,35]
PROFILES={'bypass':(0,0,0),'mask5_spectral35':(0,5,35),
          'mask10_spectral45':(0,10,45),'wiener5_mask15_spectral25':(5,15,25),
          'strong_mask30_spectral65':(5,30,65)}
COLS=['cohort','speaker','id','noise_type','snr_db','path','profile','cap_db',
      'reference_words','errors','wer_pct','noise_attenuation_db','si_sdr_db','dpdf_delay_samples',
      'reference','hypothesis']

def extract():
    manifest={}
    if (ROOT/'corpus_manifest.json').exists():
        return json.loads((ROOT/'corpus_manifest.json').read_text())
    spks=set(sum(SPEAKERS.values(),[]));SRC.mkdir(exist_ok=True)
    with tarfile.open(LIBRI_TAR,'r:gz') as tar:
        for mem in tar:
            bits=Path(mem.name).parts
            if len(bits)!=5 or bits[2] not in spks or not (mem.name.endswith('.flac') or mem.name.endswith('.txt')):
                continue
            path=SRC / bits[2] / bits[3] / bits[4];path.parent.mkdir(parents=True,exist_ok=True)
            with tar.extractfile(mem) as f,path.open('wb') as out:
                out.write(f.read())
    for cohort,speakers in SPEAKERS.items():
        for sp in speakers:
            chapters=sorted([p for p in (SRC/sp).iterdir() if p.is_dir()])
            eligible=[]
            for chap in chapters:
                transcripts={x.split(' ',1)[0]:x.split(' ',1)[1] for x in next(chap.glob('*.trans.txt')).read_text().splitlines()}
                for f in sorted(chap.glob('*.flac')):
                    duration=sf.info(f).duration
                    if 7<=duration<=15 and 28<=len(transcripts[f.stem].split())<=75:
                        eligible.append((f,transcripts[f.stem],duration))
            if not eligible:
                raise RuntimeError(f'No valid target for {sp}')
            target,reference,dur=eligible[0]
            warm_files=[f for f in sorted((SRC/sp).rglob('*.flac')) if f!=target]
            manifest[sp]={'cohort':cohort,'target':str(target.relative_to(SRC)),'reference':reference,
                          'warmup_files':[str(f.relative_to(SRC)) for f in warm_files[:4]],
                          'target_duration':dur}
    (ROOT/'corpus_manifest.json').write_text(json.dumps(manifest,indent=2))
    return manifest

def load_speech(info):
    path=SRC/info['target'];scored,sr=sf.read(path,dtype='float32')
    assert sr==FS
    buf=[];size=0
    for p in info['warmup_files']:
        a,sr=sf.read(SRC/p,dtype='float32');assert sr==FS;buf.append(a);size+=len(a)
        if size>=10*FS:break
    assert size>=10*FS
    warm=np.concatenate(buf)[:10*FS]
    return np.r_[np.zeros(2*FS,dtype='float32'),warm,scored]

def rms(x):
    return float(np.sqrt(np.mean(np.asarray(x,dtype=np.float64)**2)))

def mixture(speech,sp,snr,noise_type):
    sos=signal.butter(4,[250,2950],btype='bandpass',fs=FS,output='sos')
    clean=signal.sosfiltfilt(sos,speech).astype(np.float32)
    seed=20261106+int(sp)*97 + (1000000 if noise_type=='colored' else 0)
    noise=np.random.default_rng(seed).standard_normal(len(clean)).astype(np.float32)
    if noise_type=='colored':
        f=np.fft.rfftfreq(len(noise),1/FS)
        shape=np.maximum(f,70)**(-0.35)
        noise=np.fft.irfft(np.fft.rfft(noise)*shape,n=len(noise)).astype(np.float32)
    noise=signal.sosfiltfilt(sos,noise).astype(np.float32)
    noise*=rms(clean[START:])/rms(noise[START:])*10**(-snr/20)
    gain=min(1,.85/max(abs(clean+noise)))
    clean*=gain;noise*=gain
    x=clean+noise
    actual=20*np.log10(rms(clean[START:])/rms(noise[START:]))
    assert abs(snr-actual)<.001
    assert len(x)==len(clean) and max(abs(x))<.90
    assert np.max(np.abs(x-clean-noise))<1e-6
    return clean,noise,x

def att(x,y):
    return 20*np.log10((rms(x[FS//2:2*FS])+1e-15)/(rms(y[FS//2:2*FS])+1e-15))

def decode(whisper,y):
    segments,_=whisper.transcribe(y[START:],language='en',beam_size=1,temperature=0,
          vad_filter=False,condition_on_previous_text=False,without_timestamps=True,max_new_tokens=128)
    return ' '.join(s.text.strip() for s in segments)

def process(cohort,noise_types=('white',)):
    m=extract();whisper=WhisperModel(str(WHISPER_DIR),device='cpu',compute_type='int8',cpu_threads=3,num_workers=1)
    import hashlib
    record_dir=ROOT/'records'/cohort
    record_dir.mkdir(parents=True,exist_ok=True)
    # One atomic JSON checkpoint per tuple; never append to a concurrently exported CSV.
    # On restart, recover completed observations from independently written small files.
    done=set()
    for rec in record_dir.glob('*.json'):
        try:
            row=json.loads(rec.read_text())
            done.add((str(row['speaker']),row['noise_type'],float(row['snr_db']),row['path']))
        except Exception:
            continue
    profiles=['bypass','mask5_spectral35','mask10_spectral45','wiener5_mask15_spectral25','strong_mask30_spectral65'] if cohort=='development' else ['bypass','mask5_spectral35','mask10_spectral45']
    # validation candidates must be frozen in advance. Only selected combo and baselines.
    if cohort=='validation':
        frozen=json.loads((ROOT/'frozen.json').read_text())
    if True:
        n=0;tic=time.monotonic()
        for sp,info in m.items():
            if info['cohort']!=cohort:continue
            speech=load_speech(info)
            for family in noise_types:
                for snr in SNRS:
                    clean,noise,x=mixture(speech,sp,snr,family)
                    cf_cache={'bypass':x}
                    inf_cache={}
                    requests=[('raw','bypass',None)]+[(f'direct_{cap}','bypass',cap) for cap in CAPS]
                    if cohort=='development':
                        # Quantify CF-alone and joint interactions; all CF→DPDF at fixed cap20,
                        # compare low-mask cap 25 too.
                        for pname in profiles[1:]:
                            requests.extend([(f'cf_{pname}',pname,None),
                                             (f'hybrid_{pname}_20',pname,20)])
                        requests.extend([(f'hybrid_{pname}_25',pname,25) for pname in profiles[1:3]])
                    else:
                        selected=frozen[str(float(snr))]
                        if selected['kind']=='hybrid':
                            requests.append((f"hybrid_{selected['profile']}_{selected['cap']}",selected['profile'],selected['cap']))
                        # low mask sensitivity, always a comparator with direct20
                        requests.append(('hybrid_mask5_spectral35_20','mask5_spectral35',20))
                        requests.append(('cf_mask5_spectral35','mask5_spectral35',None))
                    for name,pname,cap in requests:
                        key=(sp,family,snr,name)
                        if key in done:continue
                        if pname not in cf_cache:cf_cache[pname]=cf(x,PROFILES[pname])
                        xcf=cf_cache[pname]
                        delay=''
                        if name=='raw':y=x
                        elif name.startswith('cf_'):y=xcf
                        else:
                            if pname not in inf_cache:inf_cache[pname]=infer_dpdf(xcf,DPDF_MODEL)
                            enhanced,delay=inf_cache[pname]
                            y=suppression_floor(xcf,enhanced,cap)
                        hyp=decode(whisper,y)
                        errors,words=edit_distance(info['reference'],hyp)
                        row=dict(cohort=cohort,speaker=sp,id=info['target'],noise_type=family,snr_db=snr,
                            path=name,profile=pname,cap_db=cap or '',reference_words=words,errors=errors,
                            wer_pct=round(100*errors/words,4),noise_attenuation_db=round(att(x,y),4),
                            si_sdr_db=round(si_sdr(clean[START:],y[START:]),4),dpdf_delay_samples=delay,
                            reference=info['reference'],hypothesis=hyp)
                        token=hashlib.sha256(json.dumps([sp,family,snr,name]).encode()).hexdigest()[:24]
                        out=record_dir/(token+'.json')
                        tmp=record_dir/(token+'.pending')
                        with tmp.open('w') as handle:
                            json.dump(row,handle)
                            handle.flush();os.fsync(handle.fileno())
                        os.replace(tmp,out)
                        done.add(key);n+=1
                        if n%12==0:print(cohort,'observations',n,'elapsed',round(time.monotonic()-tic,1),'s',sp,family,snr,name,flush=True)
        print(cohort,'completed',n,'new rows in',round(time.monotonic()-tic,1),'s',flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--phase',choices=['development','validation','extract'],required=True)
    ap.add_argument('--noise',choices=['white','colored','both'],default='white')
    args=ap.parse_args()
    if args.phase=='extract':
        print(json.dumps(extract(),indent=2))
    else:
        process(args.phase,('white','colored') if args.noise=='both' else (args.noise,))