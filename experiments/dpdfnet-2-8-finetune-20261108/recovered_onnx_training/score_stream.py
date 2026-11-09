#!/usr/bin/env python3
"""Resumable strictly paired WRR/ WER scoring for trained OR stock streaming ONNX.

Primary fixed ceiling policy from project's prior experimental validation; also
report uncapped audio separately, never post-select ceiling on final test. Uses
4s noise-only preroll to settle recurrent state, then excludes it from Whisper.
The processing uses official CEVA 8k STFT and postprocess, with fresh RNN state
per clip; WER counts S/D/I and WRR counts only correct words.
"""
import argparse, csv, json, os, pathlib, time, sys
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
BASE=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(BASE / 'DPDFNet-main'))
sys.path.insert(0,str(BASE))
from onnx_model.infer_dpdfnet_onnx import (build_session, infer_win_len, load_initial_state_from_metadata,
                 make_stft_config,preprocess_waveform,postprocess_spec,fit_length,run_onnx_streaming)
from suppression_policy import ceiling_db,suppression_floor,SNR_WEIGHTS
from score_asr import edits


def get_audio(session, init, x, sr):
    assert sr==8000
    win=infer_win_len(session, sr)
    cfg=make_stft_config(win)
    spec=preprocess_waveform(np.pad(x,(0,win)).astype('float32'),cfg)
    yp,_,runtime=run_onnx_streaming(session,spec,init)
    y=fit_length(postprocess_spec(yp,cfg),len(x))
    if not np.isfinite(y).all():raise RuntimeError('nonfinite model audio')
    return y,runtime


def aggregate(rows):
    out={}
    for condition in sorted(set(r['condition'] for r in rows)):
        data=[r for r in rows if r['condition']==condition]
        bysnr={}
        for snr in SNR_WEIGHTS:
            group=[r for r in data if r['snr_db']==snr]
            if not group: continue
            ns={k:sum(int(x[k]) for x in group) for k in ('N','S','D','I')}
            n=ns['N']
            bysnr[str(snr)]={**ns,'speakers':len(set(x['speaker'] for x in group)),
                             'WRR_pct':100*(n-ns['S']-ns['D'])/n,
                             'WER_pct':100*(ns['S']+ns['D']+ns['I'])/n}
        weighted=sum(SNR_WEIGHTS[int(s)]*v['WRR_pct'] for s,v in bysnr.items())
        out[condition]={'by_snr':bysnr,'weighted_WRR_pct':weighted,'complete':len(bysnr)==5 and all(v['speakers']==8 for v in bysnr.values())}
    return out


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--onnx',type=pathlib.Path,required=True)
    p.add_argument('--manifest',type=pathlib.Path,required=True)
    p.add_argument('--whisper',type=pathlib.Path,required=True)
    p.add_argument('--out',type=pathlib.Path,required=True)
    p.add_argument('--limit',type=int,default=0)
    p.add_argument('--start',type=int,default=0)
    p.add_argument('--threads',type=int,default=2)
    args=p.parse_args();args.out.mkdir(exist_ok=True,parents=True)
    from faster_whisper import WhisperModel
    whisper=WhisperModel(str(args.whisper),device='cpu',compute_type='int8',cpu_threads=args.threads,num_workers=1)
    session=build_session(args.onnx); meta=session.get_modelmeta().custom_metadata_map
    if int(meta.get('sample_rate',0))!=8000:raise ValueError('Wrong sample rate')
    init=load_initial_state_from_metadata(session)
    cases=json.loads(args.manifest.read_text())['rows']
    if args.limit:cases=cases[args.start:args.start+args.limit]
    else: cases=cases[args.start:]
    for index,item in enumerate(cases,args.start):
        out_path=args.out/(item['name']+'.json')
        if out_path.exists():continue
        audio,sr=sf.read(args.manifest.parent/item['input'],dtype='float32')
        y,runtime=get_audio(session,init,audio,sr)
        pre=int(round(item['preroll_s']*sr)); cap=ceiling_db(item['snr_db'])
        datum=[]
        for condition,signal in [('uncapped',y),('capped',suppression_floor(audio,y,cap))]:
            target=resample_poly(signal[pre:],2,1).astype(np.float32)
            segs,_=whisper.transcribe(target,language='en',beam_size=2,
                vad_filter=False,temperature=0,condition_on_previous_text=False,without_timestamps=True)
            hyp=' '.join(s.text.strip() for s in segs)
            datum.append({'name':item['name'],'condition':condition,'speaker':item['speaker'],
                          'snr_db':int(item['snr_db']),'cap_db':cap,
                          'ref':item['reference'],'hyp':hyp,
                          **edits(item['reference'],hyp),'inference_seconds':runtime,
                          'audio_seconds':len(audio)/sr})
        tmp=out_path.with_suffix('.tmp');tmp.write_text(json.dumps(datum));os.replace(tmp,out_path)
        print(index,item['name'],[(r['condition'],r['N']-r['S']-r['D'],r['S']+r['D']+r['I']) for r in datum],round(runtime,2),flush=True)
    allrows=[r for fp in args.out.glob('*.json') for r in json.loads(fp.read_text()) if isinstance(r,dict) and 'N' in r]
    if allrows:
        result=aggregate(allrows)
        (args.out/'aggregate.json').write_text(json.dumps(result,indent=2))
        print('SUMMARY',json.dumps({k:{'WRR':v['weighted_WRR_pct'],'complete':v['complete']} for k,v in result.items()}),flush=True)

if __name__=='__main__': main()