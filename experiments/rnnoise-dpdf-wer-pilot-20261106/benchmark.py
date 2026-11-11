#!/usr/bin/env python3
"""Paired, transcript-grounded SSB noise reduction WER benchmark.

Inputs: original unaltered 16 kHz FLAC clips with verified LibriSpeech test
transcripts in the supplied SSB_LibriSpeech_FLAC_part_04.zip. Inputs are
band-limited once and mixed with identical noise for each engine. No Wiener,
mask, spectral noise suppressor, gate, ALC or neural dry/wet mixing is used.
Noise conditions and models are isolated; no clip-specific tuning.

For each source process full audio including warm-up; evaluate only after
manifest-defined eval_start_s. WER is global micro error count / ref words.

Optional RNNoise requires pyrnnoise separately; if absent, explicitly record
unavailable, NEVER replace with a different denoiser.
"""
from __future__ import annotations
import argparse, csv, io, json, re, subprocess, time, warnings
from pathlib import Path
from zipfile import ZipFile
import numpy as np
import soundfile as sf
from scipy.signal import butter,sosfilt,resample_poly

ARCHIVE=Path(__file__).resolve().parent.parent/'work/gaussian_eval/audio/SSB_LibriSpeech_FLAC_part_04.zip'
DPDF_MODEL=Path('/Users/mbiehl/Library/Caches/dpdfnet/models/dpdfnet2_8khz.onnx')
ASR_MODEL=Path(__file__).resolve().parent.parent/'work/gaussian_eval/whisper_local'
SAMPLE_IDS=('test_260_123286_0000','test_3729_6852_0000','test_7127_75946_0001')
SNR_LEVELS=(-10,-5,0,5)
SOX_RATE=8000

# Do not remove transient consonants outside of necessary SSB receiver passband.
BAND_SOS=butter(5,[300,3100], btype='bandpass',fs=8000,output='sos')

def canonical(s):
    """Lowercase, punctuation-free word lists with identical normalization."""
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?",str(s).lower().replace('’',"'"))

def edits(ref,hyp):
    """Return substitutions, deletions, insertions via deterministic Levenshtein."""
    a,b=canonical(ref),canonical(hyp)
    prev=[(j,0,0,j) for j in range(len(b)+1)]
    for i,x in enumerate(a,1):
        cur=[(i,0,i,0)]
        for j,y in enumerate(b,1):
            diagonal=tuple(prev[j-1][k]+(int(x!=y) if k==0 else int(x!=y) if k==1 else 0) for k in range(4))
            # diagonal= (total_edits, substitutions, 0 deleted, 0 inserted)
            delete=(prev[j][0]+1,prev[j][1],prev[j][2]+1,prev[j][3])
            insert=(cur[j-1][0]+1,cur[j-1][1],cur[j-1][2],cur[j-1][3]+1)
            cur.append(min((diagonal,delete,insert),key=lambda t:(t[0],t[3],t[2])))
        prev=cur
    _,s,d,ins=prev[-1]
    assert s+d+ins == prev[-1][0]
    return {'n_ref':len(a),'S':s,'D':d,'I':ins,'err':s+d+ins,
            'wer':100*(s+d+ins)/len(a) if len(a) else None}

def load_source(z, manifest, clip_id):
    r=next(r for r in manifest if r['clip_id']==clip_id and r['split']=='test')
    x,sr=sf.read(io.BytesIO(z.read('SSB_LibriSpeech_FLAC_75s/'+r['relative_path'])),dtype='float32')
    assert sr==16000 and x.ndim==1
    return r, resample_poly(x,1,2).astype(np.float32)

def solar_noise(path=Path('/mnt/data/Solar noise 1a.mp4')):
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-i',str(path),'-vn','-ac','1','-ar','8000','-f','f32le','pipe:1']
    raw=subprocess.check_output(cmd)
    return np.frombuffer(raw,dtype='<f4').copy()

def prepare_input(clean, noise_type, snr_db, rng, solar):
    speech=sosfilt(BAND_SOS,clean).astype(np.float32)
    if snr_db is None:
        return speech
    if noise_type=='gaussian':
        noise=rng.standard_normal(len(speech)).astype(np.float32)
    elif noise_type=='solar':
        if solar is None:raise ValueError('Missing solar recording')
        # Preloaded real installation audio, repeated without cross-channel leakage.
        noise=np.resize(solar,len(speech)).astype(np.float32)
    else: raise ValueError(noise_type)
    noise=sosfilt(BAND_SOS,noise).astype(np.float32)
    rms=lambda a:float(np.sqrt(np.mean(np.asarray(a,dtype=np.float64)**2)))
    out=speech + noise*(rms(speech)/(max(rms(noise),1.e-12)*10**(snr_db/20)))
    return np.asarray(out,dtype=np.float32)

def dpdf_process(x, model_path):
    from dpdfnet import StreamEnhancer
    m=StreamEnhancer(model='dpdfnet2_8khz',onnx_path=model_path)
    out=[]
    # Pad the end to capture the complete delayed waveform without clipping the last word.
    padded=np.pad(x,(0,400))
    for off in range(0,len(padded),800):
        out.append(m.process(padded[off:off+800],sample_rate=8000))
    z=np.concatenate(out)
    # The causal 20-ms STFT emits its first 10-ms hop after receiving
    # the first 20-ms frame: restore the missing initial output-time slot.
    initial_missing=len(padded)-len(z)
    if not 0<=initial_missing<=160:
        raise RuntimeError(f'Unexpected DPDF startup deficit {initial_missing}')
    aligned=np.pad(z,(initial_missing,0)).astype(np.float32)
    return aligned[400:400+len(x)]  # 50 ms measured (40 ms model + 10 ms startup slot)

def rnnoise_process(x):
    from pyrnnoise import RNNoise
    # RNNoise produces the previous 10-ms frame on each invocation. Supply
    # one tail frame and remove its fixed 480-sample algorithmic delay.
    y48=np.pad(resample_poly(x,6,1).astype(np.float32),(0,480))
    padding=(-len(y48))%480
    if padding:y48=np.pad(y48,(0,padding))
    model=RNNoise(sample_rate=48000)
    out=[]
    # Stateful 10 ms frames; streaming unchanged across segment boundaries.
    pcm=np.rint(np.clip(y48,-1.,1.)*32767).astype(np.int16)
    for _,fr in model.denoise_chunk(pcm.reshape(1,-1)):
        a=np.asarray(fr)
        if a.size!=480: raise RuntimeError('RNNoise returned non-480 frame')
        if np.issubdtype(a.dtype,np.integer): a=a.astype(np.float32)/32768.
        else:
            a=a.astype(np.float32)
            if np.max(np.abs(a))>1.5:a=a/32768.
        out.append(a.reshape(-1))
    z=np.concatenate(out)[480:480+len(x)*6]
    return resample_poly(z,1,6).astype(np.float32)[:len(x)]

def transcribe(model, signal_8k, start_s):
    y=resample_poly(signal_8k,2,1).astype(np.float32)
    y=y[round(start_s*16000):]
    seg,_=model.transcribe(y,language='en',task='transcribe',beam_size=5,
        temperature=0,condition_on_previous_text=False,vad_filter=False,
        word_timestamps=False)
    return ' '.join(s.text.strip() for s in seg)

def write_csv(path,rows):
    with path.open('w',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def run(args):
    from faster_whisper import WhisperModel
    from importlib.util import find_spec
    from importlib import metadata
    out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    model=WhisperModel(str(args.asr_model),device='cpu',compute_type='int8',cpu_threads=3,num_workers=1)
    solar=solar_noise(args.solar_path) if 'solar' in args.noise_types else None
    has_rnnoise=find_spec('pyrnnoise') is not None
    if not has_rnnoise:print('RNNoise is unavailable: pyrnnoise not installed; WER will not be estimated.')
    has_dpdf=find_spec('dpdfnet') is not None and args.dpdf_model.is_file()
    if not has_dpdf:print('DPDFNet-2 unavailable; no proxy will be used.')
    with ZipFile(args.archive) as z:
        mani=list(csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/manifest.csv').decode())))
        cases=[];results=[]
        for clipid in args.clipids:
            row,clean=load_source(z,mani,clipid)
            cases.append((clipid,row,clean,'none',None,clean))
            for noise in args.noise_types:
                for snr in args.snr_levels:
                    # All engines use this exact waveform; reproducible independent conditions.
                    rng=np.random.default_rng(args.seed+int(clipid.split('_')[1])*53+int(snr)*109+ (0 if noise=='gaussian' else 123))
                    mixed=prepare_input(clean,noise,snr,rng,solar)
                    cases.append((clipid,row,clean,noise,snr,mixed))
        for idx,(clipid,row,clean,noise,snr,mixed) in enumerate(cases):
            engines={'unprocessed':mixed}
            started=time.time()
            if has_dpdf:engines['dpdfnet2']=dpdf_process(mixed,args.dpdf_model)
            if has_rnnoise:engines['rnnoise']=rnnoise_process(mixed)
            for eng,wav in engines.items():
                if args.wav and (noise!='none') and snr in (-5,0):
                    sf.write(str(out/f'{clipid}_{noise}_{snr}_{eng}.wav'),wav,8000,subtype='PCM_16')
                hyp=transcribe(model,wav,float(row['eval_start_s']))
                err=edits(row['eval_reference_text'],hyp)
                results.append({'clip_id':clipid,'speaker_id':row['speaker_id'],'noise':noise,'snr_db':snr if snr is not None else 'clean','engine':eng,'asr':'local-whisper-base.en','eval_start_s':row['eval_start_s'],
                                'eval_duration_s':row['eval_duration_s'],**err,
                                'reference':row['eval_reference_text'],'hypothesis':hyp})
            print(f'[{idx+1}/{len(cases)}] {clipid} {noise} {snr} '+
                  ' '.join(f"{r['engine']}={r['wer']:.1f}%" for r in results[-len(engines):])+f' {time.time()-started:.1f}s',flush=True)
            write_csv(out/'per_clip_wer.csv',results)
    pooled=[]
    for (noise,snr,eng) in sorted({(r['noise'],str(r['snr_db']),r['engine']) for r in results}):
        group=[r for r in results if r['noise']==noise and str(r['snr_db'])==snr and r['engine']==eng]
        n=sum(r['n_ref'] for r in group)
        d={'noise':noise,'snr_db':snr,'engine':eng,'n_clips':len(group),'n_speakers':len(set(r['speaker_id'] for r in group)),
           'n_ref':n,'S':sum(r['S'] for r in group),'D':sum(r['D'] for r in group),'I':sum(r['I'] for r in group)}
        d['wer']=100*(d['S']+d['D']+d['I'])/n
        pooled.append(d)
    write_csv(out/'pooled_by_snr.csv',pooled)
    info={'seed':args.seed,'SNR_levels':args.snr_levels,'noise_types':args.noise_types,'clips':args.clipids,
          'dpdfnet_weights':str(args.dpdf_model),'whisper_model':str(args.asr_model),
          'word_normalization':'lowercase ASCII alphanumerics with apostrophes retained',
          'receiver_band':'300-3100 Hz, Butterworth order 5 SOS causal',
          'conventional_noise_suppression':'off','rnnoise_available':has_rnnoise,
          'DPDF_available':has_dpdf,'solar_path':str(args.solar_path),'evaluation':'filter full clip; crop after eval_start_s',
          'rnnoise_note':'Unmodified stock model via pyrnnoise when installed; no user-tunable attack in stock public wrapper.'}
    (out/'conditions.json').write_text(json.dumps(info,indent=2))
    print('Done. Results:',out)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,default=ARCHIVE)
    p.add_argument('--dpdf-model',type=Path,default=DPDF_MODEL)
    p.add_argument('--asr-model',type=Path,default=ASR_MODEL)
    p.add_argument('--clipids',nargs='+',default=list(SAMPLE_IDS))
    p.add_argument('--snr-levels',type=int,nargs='+',default=list(SNR_LEVELS))
    p.add_argument('--noise-types',nargs='+',choices=['gaussian','solar'],default=['gaussian','solar'])
    p.add_argument('--seed',type=int,default=20261106)
    p.add_argument('--solar-path',type=Path,default=Path('/mnt/data/Solar noise 1a.mp4'))
    p.add_argument('--wav',action='store_true')
    p.add_argument('--output',default='/mnt/data/ssb_benchmark/results')
    run(p.parse_args())