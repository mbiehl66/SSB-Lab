#!/usr/bin/env python3
"""Build fixed, eight-speaker disjoint, transcribed WRR validation set.

Source: the supplied SSB_transcripts.zip (LibriSpeech train-clean-100 texts),
using ONLY validation speakers from `data/manifest.json`, NEVER test-clean.
Generated held-out 8 speakers * 5 SNRs, 2 utterances each, with noise pre-roll.
All mixtures are deterministic and identical for DPDFNet-2 and DPDFNet-8.
"""
import argparse
import json
import zipfile
from pathlib import Path

import numpy as np
import soundfile as sf
from mixtures import SR, make_noise, mix_at_snr
from suppression_policy import SNRS, ceiling_db


def transcription_lookup(transcript_zip):
    transcripts={}
    with zipfile.ZipFile(transcript_zip) as z:
        for name in sorted(z.namelist()):
            if name.endswith('.trans.txt'):
                for line in z.read(name).decode('utf8').splitlines():
                    parts=line.strip().split(maxsplit=1)
                    if len(parts)==2:
                        if parts[0] in transcripts and transcripts[parts[0]] != parts[1]:
                            raise ValueError(f'Conflicting transcript {parts[0]}')
                        transcripts[parts[0]]=parts[1]
    return transcripts


def build(data_manifest, transcripts_zip, out_dir, seed=20261108):
    manifest=json.loads(Path(data_manifest).read_text())
    root=Path(data_manifest).parent
    vsp=manifest['val_speakers']
    tsp=set(manifest['train_speakers'])
    if set(vsp) & tsp or len(vsp)!=8:
        raise ValueError('Validation speakers not eight/disjoint')
    lookup=transcription_lookup(transcripts_zip)
    noises=[r for r in manifest['noise'] if r['split']=='val']
    if not noises or not vsp:
        raise ValueError('Validation corpus incomplete')
    out_dir=Path(out_dir);out_dir.mkdir(parents=True,exist_ok=True)
    rows=[]
    for idx,sp in enumerate(sorted(vsp)):
        candidates=sorted((r for r in manifest['speech'] if r['split']=='val' and r['speaker']==sp and Path(r['source']).stem in lookup),key=lambda r:r['source'])
        if len(candidates)<2:
            raise ValueError(f'Fewer than 2 transcribed utterances for {sp}')
        # Source text is reserved within validation, never derived from a test speaker.
        picks=candidates[:2]
        clean=np.concatenate([np.zeros(round(.35*SR),dtype=np.float32),np.load(root/picks[0]['path']),np.zeros(round(.35*SR),dtype=np.float32),np.load(root/picks[1]['path'])]).astype(np.float32)
        text=' '.join(lookup[Path(r['source']).stem] for r in picks)
        if clean.size<SR*3 or len(text.split())<5:
            raise ValueError(f'Invalid WRR validation utterance for {sp}')
        for snr in SNRS:
            rng=np.random.default_rng(seed+idx*1999+(snr+20)*31)
            noise=make_noise(noises,root,len(clean)/SR,rng)
            mixed,scale=mix_at_snr(clean,noise,snr)
            preroll=make_noise(noises,root,4.0,rng)*scale
            audio=np.concatenate([preroll,mixed]).astype(np.float32)
            name=f'val_speaker_{sp}_snr_{snr:+d}'
            sf.write(out_dir/f'{name}.wav',audio,SR,subtype='FLOAT')
            rows.append({'name':name,'input':f'{name}.wav','speaker':sp,
                         'snr_db':snr,'max_attn_db':ceiling_db(snr),
                         'reference':text,'utterances':[Path(r['source']).stem for r in picks],
                         'preroll_s':4.,'speech_s':len(clean)/SR})
    result={'corpus':'validation-only train-clean subset', 'source_transcripts':Path(transcripts_zip).name,
            'seed':seed,'train_speakers':sorted(tsp),'val_speakers':sorted(vsp),
            'snrs_db':list(SNRS),'role':'WRR checkpoint selection only; NOT independent test',
            'ceilings':'prespecified post-model STFT magnitude floors; -10 and +10 provisional',
            'rows':rows}
    (out_dir/'evaluation_manifest.json').write_text(json.dumps(result,indent=2))
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data-manifest',type=Path,default=Path('data/manifest.json'))
    p.add_argument('--transcripts',type=Path,required=True);p.add_argument('--output',type=Path,default=Path('wrr_validation'))
    a=p.parse_args();m=build(a.data_manifest,a.transcripts,a.output);print(f"WRR-validation: {len(m['rows'])} cases from 8 validation speakers")