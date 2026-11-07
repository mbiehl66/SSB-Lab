#!/usr/bin/env python3
"""Matched RNNoise 3-way vs archived RAW/DPDFNet-2 transcript-level WER.

Requires authentic pyrnnoise and the EXACT archived test data/ASR checkpoint.
Refuses to invent results if dependencies are unavailable.
"""
from __future__ import annotations
import argparse,csv,hashlib,io,json,sys,time,traceback
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from paired_baseline import (ARCHIVE, DPDF_MODEL, ASR_MODEL, SAMPLE_IDS,
  load_source,prepare_input,solar_noise,transcribe,edits,write_csv)
from rn_variants import Parameters, process_three

HERE=Path(__file__).resolve().parent
DEFAULT_OLD=Path('/mnt/data/ssb_benchmark/results/per_clip_wer.csv')


def load_old(path):
    with open(path,newline='') as h:rows=list(csv.DictReader(h))
    keys={(r['clip_id'],r['noise'],str(r['snr_db']),r['engine']) for r in rows}
    assert len(keys)==len(rows),'Previous benchmark contains duplicate condition keys'
    assert len(rows)==54,'Expected 54 archived raw+DPDF observations'
    return rows


def run(args):
    try:
        from native_core import native_stock
        from faster_whisper import WhisperModel
        from importlib import metadata
    except Exception as exc:
        raise RuntimeError('Genuine pyrnnoise and offline Faster-Whisper must be installed. No model fallback.') from exc
    assert args.archive.is_file() and args.asr_model.is_dir() and args.solar_path.is_file()
    assert args.previous.is_file()
    previous=load_old(args.previous)
    prev_map={(r['clip_id'],r['noise'],str(r['snr_db']),r['engine']):r for r in previous}
    out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    p=Parameters()
    asr=WhisperModel(str(args.asr_model),device='cpu',compute_type='int8',cpu_threads=args.cpu_threads,num_workers=1)
    solar=solar_noise(args.solar_path)
    allrows=[];evidence=[]
    with ZipFile(args.archive) as z:
        mani=list(csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/manifest.csv').decode())))
        conditions=[]
        for cid in SAMPLE_IDS:
            meta,clean=load_source(z,mani,cid)
            conditions.append((cid,meta,'none','clean',clean))
            for noise in ('gaussian','solar'):
                for snr in (-10,-5,0,5):
                    rng=np.random.default_rng(20261106+int(cid.split('_')[1])*53+int(snr)*109+(0 if noise=='gaussian' else 123))
                    mixed=prepare_input(clean,noise,snr,rng,solar)
                    conditions.append((cid,meta,noise,str(snr),mixed))
        for i,(cid,meta,noise,snr,mixed) in enumerate(conditions,1):
            t0=time.monotonic()
            tracks,diag=process_three(mixed,p)
            evidence.append({'clip_id':cid,'noise':noise,'snr_db':snr,'input_sha256':hashlib.sha256(mixed.tobytes()).hexdigest(),**diag})
            for engine,wave in tracks.items():
                hyp=transcribe(asr,wave,float(meta['eval_start_s']))
                err=edits(meta['eval_reference_text'],hyp)
                allrows.append({'clip_id':cid,'speaker_id':meta['speaker_id'],'noise':noise,
                  'snr_db':snr,'engine':engine,'asr':'local-whisper-base.en',
                  'eval_start_s':meta['eval_start_s'],'eval_duration_s':meta['eval_duration_s'],
                  **err,'reference':meta['eval_reference_text'],'hypothesis':hyp})
            # Save completed observations atomically, retaining partial evidence if interrupted.
            tmp=out/'per_clip_wer.tmp';write_csv(tmp,allrows);tmp.replace(out/'per_clip_wer.csv')
            print(f'{i}/{len(conditions)} {cid} {noise} {snr} '+
                  ' '.join(f'{r["engine"]}={r["wer"]:.2f}%' for r in allrows[-3:])+
                  f' onsets={len(diag["onsets_frames"])} t={time.monotonic()-t0:.1f}s',flush=True)
    all_combined=previous+allrows
    write_csv(out/'all_matched_wer.csv',all_combined)
    pooled=[]
    cases=sorted({(r['noise'],str(r['snr_db']),r['engine']) for r in all_combined})
    for noise,snr,eng in cases:
        group=[r for r in all_combined if r['noise']==noise and str(r['snr_db'])==snr and r['engine']==eng]
        N=sum(int(r['n_ref']) for r in group)
        d={'noise':noise,'snr_db':snr,'engine':eng,'n_clips':len(group),'n_ref':N,
           'S':sum(int(r['S']) for r in group),'D':sum(int(r['D']) for r in group),
           'I':sum(int(r['I']) for r in group)}
        d['wer']=100*(d['S']+d['D']+d['I'])/N
        pooled.append(d)
    write_csv(out/'pooled_wer.csv',pooled)
    (out/'onset_diagnostics.json').write_text(json.dumps(evidence,indent=2))
    import importlib.metadata
    (out/'provenance.json').write_text(json.dumps({'experiment':'RNNoise threeway matched archived DPDF',
      'native_model':'librnnoise.so bundled in pyrnnoise-0.4.5 wheel; ctypes exact C RNNoise',
      'engines':['rn-stock','rn-fast-rise','rn-onset-floor'],
      'raw_dpdf_record_source':str(args.previous),'parameters':p.__dict__,
      'condition_seed':20261106,'conventional_noise_suppression':'bypass',
      'rnnoise_native_output_alignment_ms':20,'requested_SNR_db':[-10,-5,0,5], 'noise':['gaussian','solar'],
      'claims':'RN corrections are post-model STFT onset interventions, not native RNNoise attack settings'},indent=2))
    print('WER experiment complete, records='+str(len(allrows)))

if __name__=='__main__':
    pa=argparse.ArgumentParser()
    pa.add_argument('--archive',type=Path,default=ARCHIVE)
    pa.add_argument('--asr-model',type=Path,default=ASR_MODEL)
    pa.add_argument('--solar-path',type=Path,default=Path('/mnt/data/Solar noise 1a.mp4'))
    pa.add_argument('--previous',type=Path,default=DEFAULT_OLD)
    pa.add_argument('--output',type=Path,default=HERE/'results')
    pa.add_argument('--cpu-threads',type=int,default=3)
    try:run(pa.parse_args())
    except Exception as e:print(f'REQUIREMENT UNSATISFIED: {e}',file=sys.stderr);sys.exit(2)