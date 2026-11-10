#!/usr/bin/env python3
"""Reproducible DPDFNet ONNX WRR scorer for speaker-disjoint 5-SNR validation.

Records each clip independently for interruption-safe resume. WER and the
S/D/I components are required, never report WRR alone. For complete checkpoint
selection require all 8 validation speakers, do not use test-clean holdout.
"""
import argparse,json,time,os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/"DPDFNet-main"))
import numpy as np,soundfile as sf
from scipy.signal import resample_poly
from faster_whisper import WhisperModel
from score_asr import edits
from suppression_policy import ceiling_db,suppression_floor,SNR_WEIGHTS,weighted_wrr
from onnx_model.infer_dpdfnet_onnx import (build_session,infer_win_len,load_initial_state_from_metadata,enhance_file_onnx)

def run(args):
    data=json.loads(args.manifest.read_text());rows=data['rows']
    if len(rows)!=40 or {int(r['snr_db']) for r in rows}!=set(SNR_WEIGHTS):
        raise ValueError('Expected complete 40-case / 5-SNR validation manifest')
    if args.speaker:
        rows=[r for r in rows if str(r['speaker'])==str(args.speaker)]
    args.output.mkdir(parents=True,exist_ok=True)
    results=args.output/'observations';results.mkdir(exist_ok=True)
    samples_dir=args.output/'audio';samples_dir.mkdir(exist_ok=True)
    session=build_session(args.onnx) if args.onnx else None
    if session:
        win=infer_win_len(session,8000)
        init=load_initial_state_from_metadata(session)
    asr=WhisperModel(str(args.asr),device='cpu',compute_type='int8',cpu_threads=args.asr_threads)
    out=[];started=time.monotonic()
    for r in rows:
        key=r['name'];save=results/(key+'.json')
        if save.exists():
            item=json.loads(save.read_text())
            if item['input_name']!=r['input'] or item['reference']!=r['reference']:
                raise ValueError('Existing observation does not match input')
            out.append(item);continue
        inp=args.manifest.parent/r['input'];x,sr=sf.read(inp,dtype='float32')
        if sr!=8000 or x.ndim!=1:raise ValueError(str(inp))
        cap=float(ceiling_db(r['snr_db']))
        if session:
            unc=samples_dir/(key+'__uncapped.wav')
            _,_,_,_,rtf=enhance_file_onnx(session,init,8000,win,inp,unc,attn_limit_db=None)
            pred,_=sf.read(unc,dtype='float32')
            enhanced=suppression_floor(x,pred,cap)
            sf.write(samples_dir/(key+'.wav'),enhanced,8000)
        else:enhanced=x;rtf=0.
        pre=int(round(float(r['preroll_s'])*8000))
        audio=resample_poly(enhanced[pre:],2,1).astype(np.float32)
        segments,_=asr.transcribe(audio,language='en',beam_size=2,temperature=0,
              vad_filter=False,condition_on_previous_text=False)
        hyp=' '.join(s.text.strip() for s in segments)
        err=edits(r['reference'],hyp)
        item={'name':key,'input_name':r['input'],'speaker':str(r['speaker']),'snr_db':int(r['snr_db']),
              'ceiling_db':cap if session else None,'rtf':float(rtf),'reference':r['reference'],
              'noise_family':r.get('noise_family'),
              'hypothesis':hyp,**err}
        item['WRR_pct']=100*(err['N']-err['S']-err['D'])/err['N']
        item['WER_pct']=100*(err['S']+err['D']+err['I'])/err['N']
        tmp=save.with_suffix('.tmp');tmp.write_text(json.dumps(item,indent=2));os.replace(tmp,save)
        out.append(item);print(json.dumps({k:item[k] for k in ['name','WRR_pct','WER_pct','N','S','D','I']}),
                               'elapsed',round(time.monotonic()-started,1),flush=True)
    snrs=sorted(set(r['snr_db'] for r in out));groups={}
    for snr in snrs:
        items=[r for r in out if r['snr_db']==snr]
        d={key:sum(r[key] for r in items) for key in ('N','S','D','I')}
        groups[snr]={'clips':len(items),**d,'WRR_pct':100*(d['N']-d['S']-d['D'])/d['N'],
                    'WER_pct':100*(d['S']+d['D']+d['I'])/d['N']}
    if set(groups)==set(SNR_WEIGHTS):
        score=weighted_wrr({snr:groups[snr]['WRR_pct'] for snr in groups})
        wer=sum(SNR_WEIGHTS[snr]*groups[snr]['WER_pct'] for snr in groups)
    else:score=wer=None
    complete=(len(out)==40 and all(d['clips']==8 for d in groups.values()))
    by_family_snr={}
    if any(row.get('noise_family') for row in out):
        for snr in snrs:
            for family in sorted({row['noise_family'] for row in out if row.get('noise_family')}):
                subset=[row for row in out if row['snr_db']==snr and row.get('noise_family')==family]
                if subset:
                    n=sum(row['N'] for row in subset)
                    by_family_snr[f'{snr}:{family}']={'clips':len(subset),'N':n,
                        'WRR_pct':100*sum(row['N']-row['S']-row['D'] for row in subset)/n}
    report={'complete_eight_speaker_validation':complete,'eligible_for_checkpoint_selection':complete,
            'method_onnx':str(args.onnx) if args.onnx else 'raw','speakers':len(set(r['speaker'] for r in out)),
            'conditions':len(out),'weights':SNR_WEIGHTS,'weighted_WRR_pct':score,'weighted_WER_pct':wer,
            'by_snr':{str(k):v for k,v in groups.items()},'by_noise_family_snr':by_family_snr,
            'warning':None if complete else 'Diagnostic only: not eight-speaker checkpoint selection.'}
    (args.output/'summary.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({k:report[k] for k in ['complete_eight_speaker_validation','weighted_WRR_pct','weighted_WER_pct','conditions']}))
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--manifest',required=True,type=Path)
    p.add_argument('--onnx',type=Path,default=None)
    p.add_argument('--asr',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--speaker',default=None,help='Exploratory diagnostic only, not checkpoint selection')
    p.add_argument('--asr-threads',type=int,default=2)
    run(p.parse_args())