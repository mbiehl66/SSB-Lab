"""Reproducible paired WER test of actual WDSP 2.11 Standard/Premium neural speech models.
Input is single-pass 300–3100 Hz receiver bandpass plus matched bandlimited Gaussian noise;
no other conventional suppressor. Same Gaussian random field across SNR within clip by default.
"""
import sys,os,csv,json,io,time,hashlib,argparse
from zipfile import ZipFile
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
import soundfile as sf
ROOT=Path(__file__).resolve().parent.parent.parent/'work/gaussian_eval';OUT=Path(os.environ.get('WDSP_OUT',str(ROOT/'results')));OUT.mkdir(exist_ok=True)
sys.path.insert(0,str(ROOT/'previous/baseline'));import benchmark as base
sys.path.insert(0,str(ROOT));from run_wdsp import process
from faster_whisper import WhisperModel
base.ASR_MODEL=ROOT/'whisper_local/models--Systran--faster-whisper-base.en/snapshots/3d3d5dee26484f91867d81cb899cfcf72b96be6c'

def get_case(clipid, snr, variant='matched'):
    with ZipFile(base.ARCHIVE) as z:
        mani=list(csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/manifest.csv').decode())))
        r,x=base.load_source(z,mani,clipid)
    # The legacy seed is exactly from the previous RN/RNN/DPDF paired experiments;
    # matched uses one seed per speaker for all SNRs to isolate noise amplitude.
    seed=(20261107+int(clipid.split('_')[1])*53+700001) if variant=='confirm' else (20261106+int(clipid.split('_')[1])*53 + (int(snr)*109 if variant=='legacy' else 0))
    mixed=base.prepare_input(x,'gaussian',snr,np.random.default_rng(seed),None)
    # On clean bandpass speech (without silence mask), audit scored-region nominal SNR.
    clean=base.prepare_input(x,'gaussian',None,None,None)
    istart=round(float(r['eval_start_s'])*8000)
    actual=20*np.log10(np.sqrt(np.mean(clean[istart:].astype(float)**2))/np.sqrt(np.mean((mixed-clean)[istart:].astype(float)**2)))
    return r,mixed,actual

def wdsp_8khz(x,slot):
    x16=resample_poly(x,2,1)
    y16, delay=process(x16,slot=slot,mask_floor_db=-20.0,align=True)
    y8=resample_poly(y16,1,2).astype('float32')
    return y8[:len(x)], delay

def run_task(spec):
    clip,snr,variant,engs=spec
    # New ASR instance per process to avoid CTranslate2 and PyTorch child-process conflicts.
    from faster_whisper import WhisperModel
    mod=WhisperModel(str(base.ASR_MODEL),device='cpu',compute_type='int8',cpu_threads=1,num_workers=1)
    r,x,actual=get_case(clip,snr,variant)
    ih=hashlib.sha256(x.tobytes()).hexdigest()
    d=[]
    for engine in engs:
        start=time.time()
        if engine=='unprocessed':y=x
        elif engine=='dpdfnet2':y=base.dpdf_process(x,base.DPDF_MODEL)
        elif engine=='wdsp_standard':y,delay=wdsp_8khz(x,0)
        elif engine=='wdsp_premium':y,delay=wdsp_8khz(x,1)
        else:raise ValueError(engine)
        if variant=='matched' and clip==base.SAMPLE_IDS[0] and snr in (-5,0) and engine in ('unprocessed','dpdfnet2','wdsp_standard','wdsp_premium'):
            dest=ROOT/'listening';dest.mkdir(exist_ok=True)
            sf.write(dest/f'{clip}_{variant}_{snr}_{engine}.flac',y,8000)
        hyp=base.transcribe(mod,y,float(r['eval_start_s']))
        wer=base.edits(r['eval_reference_text'],hyp)
        d.append(dict(clip_id=clip,speaker_id=r['speaker_id'],snr_db=snr,variant=variant,engine=engine,actual_eval_snr_db=round(actual,4),input_sha256=ih,eval_start_s=r['eval_start_s'],**wer,reference=r['eval_reference_text'],hypothesis=hyp,seconds=round(time.time()-start,2)))
    return d

def persist(rows):
    import pandas as pd
    df=pd.DataFrame(rows)
    df.to_csv(OUT/'observations.csv',index=False)
    agg=(df.groupby(['variant','snr_db','engine'],as_index=False,sort=True).agg(n_clips=('clip_id','size'),n_speakers=('speaker_id','nunique'),n_ref=('n_ref','sum'),S=('S','sum'),D=('D','sum'),I=('I','sum')))
    agg['WER_pct']=100*(agg.S+agg.D+agg.I)/agg.n_ref
    agg.to_csv(OUT/'pooled.csv',index=False)
    return agg

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--clips',nargs='+',default=list(base.SAMPLE_IDS));p.add_argument('--snrs',nargs='+',type=float,default=[-10,-5,0,5]);p.add_argument('--variant',default='matched',choices=['matched','legacy','confirm']);p.add_argument('--engines',nargs='+',default=['unprocessed','dpdfnet2','wdsp_standard','wdsp_premium']);p.add_argument('--jobs',type=int,default=3);p.add_argument('--resume',action='store_true');a=p.parse_args()
    if a.variant=='legacy':assert all(int(k)==k for k in a.snrs)
    todo=[(c,k,a.variant,a.engines) for c in a.clips for k in a.snrs]
    rows=[]
    if a.resume and (OUT/'observations.csv').is_file():
        import pandas as pd
        rows=pd.read_csv(OUT/'observations.csv').to_dict('records')
        done={(r['clip_id'],r['snr_db'],r['variant']) for r in rows}
        todo=[t for t in todo if (t[0],t[1],t[2]) not in done]
    print('START',len(todo),'cases',len(rows),'prior rows',flush=True)
    if a.jobs==1:
        for i,t in enumerate(todo,1):
            z=run_task(t);rows+=z;persist(rows)
            print(f'COMPLETED {i}/{len(todo)} {t[:3]} '+' '.join(f'{v["engine"]}:{v["wer"]:.2f} S{v["S"]} D{v["D"]} I{v["I"]}' for v in z),flush=True)
    else:
        import concurrent.futures as f
        with f.ProcessPoolExecutor(max_workers=a.jobs) as pool:
            futures={pool.submit(run_task,t):t for t in todo}
            for i,fut in enumerate(f.as_completed(futures),1):
                t=futures[fut]
                try:z=fut.result()
                except Exception as e:
                    print('ERROR',t,repr(e),flush=True);continue
                rows+=z;persist(rows)
                print(f'COMPLETED {i}/{len(todo)} {t[:3]} '+' '.join(f'{v["engine"]}:{v["wer"]:.2f} S{v["S"]} D{v["D"]} I{v["I"]}' for v in z),flush=True)
    print('TOTAL\n',persist(rows).to_string(index=False),flush=True)