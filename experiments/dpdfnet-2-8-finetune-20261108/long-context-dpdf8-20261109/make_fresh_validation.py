#!/usr/bin/env python3
"""Freeze a new, unseen dev-clean cohort for DPDFNet-8 WRR model selection.

Eight previously unused dev-clean speakers, 2 utterances per speaker, 5 SNRs;
exactly 2 clips per noise family at each SNR. No test-clean access.
The speaker choice is deterministic and frozen BEFORE listening or ASR scoring.
"""
import argparse,hashlib,io,json,tarfile
from collections import Counter
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly,butter,sosfiltfilt
from mixtures import SR,mix_at_snr
from make_balanced_noise_validation import noise_for_family,FAMILIES
from suppression_policy import SNR_WEIGHTS,ceiling_db

PREVIOUS_DEV_CLEAN_SPEAKERS=frozenset({'2412','2803','3000','3081','3170','3536','3752','3853'})
SEED=20261110


def freeze_speakers(dev_speakers,train_speakers,val_speakers,seed=SEED):
    available=sorted(set(dev_speakers)-PREVIOUS_DEV_CLEAN_SPEAKERS-set(train_speakers)-set(val_speakers),key=int)
    if len(available)<8:raise ValueError('Fewer than eight genuinely unused development speakers')
    rng=np.random.default_rng(seed)
    return sorted((str(x) for x in rng.choice(available,8,replace=False)),key=int)


def speech_bandlimit(x,sr):
    if sr!=16000:raise ValueError(f'Expected dev-clean 16000 Hz; got {sr}')
    y=resample_poly(x,1,2).astype(np.float32)
    # Causal receiver-like filter, same speech band as the existing 8 kHz corpus.
    sos=butter(5,[280,3100],btype='bandpass',fs=SR,output='sos')
    y=sosfiltfilt(sos,y).astype(np.float32)
    return y


def source_speakers(tar_path):
    with tarfile.open(tar_path,'r:gz') as tf:
        return sorted({Path(m.name).parts[2] for m in tf if m.name.endswith('.flac') and len(Path(m.name).parts)==5},key=int)


def build(dev_tar,train_manifest,out,seed=SEED):
    dev_tar=Path(dev_tar);train_manifest=Path(train_manifest);out=Path(out)
    current=json.loads(train_manifest.read_text());root=train_manifest.parent
    dev_speakers=source_speakers(dev_tar)
    speakers=freeze_speakers(dev_speakers,current['train_speakers'],current['val_speakers'],seed)
    noises=[r for r in current['noise'] if r['split']=='val']
    if len(noises)!=2 or not any('Solar' in r['source'] for r in noises) or not any('Furnace' in r['source'] for r in noises):
        raise ValueError('Independent validation-only environmental noise missing')
    # Only decode selected new speakers, never the reserved test-clean split.
    transcripts={};wav={}
    with tarfile.open(dev_tar,'r:gz') as tf:
        for member in tf:
            parts=Path(member.name).parts
            if len(parts)!=5 or parts[2] not in speakers or not member.isfile():continue
            f=tf.extractfile(member)
            if f is None:continue
            if member.name.endswith('.trans.txt'):
                for line in f.read().decode('utf-8').splitlines():
                    uid,sep,words=line.partition(' ')
                    if sep:transcripts[uid]=words.strip()
            elif member.name.endswith('.flac'):
                uid=Path(member.name).stem
                wav[uid]=f.read()
    clean_by_speaker={};selected={};source_hashes={}
    for sp in speakers:
        candidates=[]
        for uid,data in wav.items():
            if not uid.startswith(sp+'-') or uid not in transcripts:continue
            info=sf.info(io.BytesIO(data))
            if 4 <= info.duration <= 18 and len(transcripts[uid].split())>=7:
                candidates.append(uid)
        picks=sorted(candidates)[:2]
        if len(picks)!=2:raise ValueError(f'Not enough dev-clean transcribed utterances for speaker {sp}')
        seq=[]
        for uid in picks:
            audio,sr=sf.read(io.BytesIO(wav[uid]),dtype='float32')
            if audio.ndim!=1:raise ValueError(f'Not mono: {uid}')
            seq.extend((np.zeros(round(.35*SR),np.float32),speech_bandlimit(audio,sr)))
            source_hashes[uid]=hashlib.sha256(wav[uid]).hexdigest()
        clean_by_speaker[sp]=np.concatenate(seq).astype(np.float32)
        selected[sp]={'utterances':picks,'reference':' '.join(transcripts[uid] for uid in picks)}
    out.mkdir(parents=True,exist_ok=True)
    rows=[]
    snrs=sorted(SNR_WEIGHTS)
    for i,sp in enumerate(speakers):
        clean=clean_by_speaker[sp]
        for z,snr in enumerate(snrs):
            # Rotated balanced assignment: each SNR has two clips per noise family.
            family=FAMILIES[(i//2+z)%len(FAMILIES)]
            rng=np.random.default_rng(seed+i*15485863+(snr+20)*19441)
            noise=noise_for_family(family,len(clean),noises,root,rng)
            mixed,scale=mix_at_snr(clean,noise,snr)
            noise_lead=noise_for_family(family,4*SR,noises,root,rng)*scale
            signal=np.concatenate((noise_lead,mixed)).astype(np.float32)
            name=f'fresh_spk{sp}_snr{snr:+d}_{family}'
            path=out/(name+'.wav')
            sf.write(path,signal,SR,subtype='FLOAT')
            rows.append({'name':name,'input':name+'.wav','speaker':sp,'snr_db':snr,
                         'noise_family':family,'max_attn_db':ceiling_db(snr),
                         'reference':selected[sp]['reference'],'utterances':selected[sp]['utterances'],
                         'preroll_s':4.0,'speech_s':len(clean)/SR,
                         'wav_sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    if len(rows)!=40 or any(Counter(x['noise_family'] for x in rows if x['snr_db']==s)!=Counter({f:2 for f in FAMILIES}) for s in snrs):
        raise AssertionError('Fresh validation is not 8×5 and noise-family balanced')
    result={'role':'NEW model-selection validation cohort (not previous 8 speakers; not final test)',
            'source':'LibriSpeech dev-clean, unrelated speakers',
            'speaker_sampling_seed':seed,'speaker_ids_frozen_before_scoring':speakers,
            'old_validation_speakers':sorted(map(str,current['val_speakers'])),
            'excluded_prior_dev_clean_speakers':sorted(PREVIOUS_DEV_CLEAN_SPEAKERS,key=int),
            'train_manifest_sha256':hashlib.sha256(train_manifest.read_bytes()).hexdigest(),
            'dev_clean_tar_sha256':None, # Huge tar hash intentionally omitted for performance.
            'source_flac_sha256':source_hashes,
            'snrs_db':snrs,'weights':{str(k):v for k,v in SNR_WEIGHTS.items()},
            'noise_families':list(FAMILIES),'family_balance':'2 samples/family/SNR',
            'noise_recordings':'same separate validation-only solar/furnace sources; synthetic noise draws regenerated',
            'caveat':'Speech is new, but environmental noise recordings are reused: this does not prove unseen-noise generalization.',
            'reference_speech':selected,'rows':rows}
    (out/'evaluation_manifest.json').write_text(json.dumps(result,indent=2))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--dev-clean',type=Path,required=True)
    p.add_argument('--training-manifest',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=build(a.dev_clean,a.training_manifest,a.output)
    print(json.dumps({'speakers':r['speaker_ids_frozen_before_scoring'],'cases':len(r['rows']),
                      'noise_families':r['noise_families']},indent=2))