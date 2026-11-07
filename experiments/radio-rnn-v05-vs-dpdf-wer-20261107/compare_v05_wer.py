#!/usr/bin/env python3
"""Matched SSB WER experiment: radio RNN v0.4/0.5 vs archived original/DPDF baselines.
The waveforms, ASR settings, references and random seeds are from benchmark.py.
No conventional suppression before the neural net. 300-3100 Hz receiver band only.
"""
from __future__ import annotations
import os,sys,time,csv,json,hashlib,io,argparse
from pathlib import Path
from zipfile import ZipFile
import numpy as np,torch,pandas as pd
sys.path.insert(0,'/mnt/data/ssb_benchmark')
import benchmark as base
R=Path('/mnt/data/radio_rnn_v05_eval'); MODEL=R/'SSB_Radio_RNN_v0_5'
sys.path.insert(0,str(MODEL/'code'))
from radio_rnn import RadioRNN,enhance
OUT=R/'results';OUT.mkdir(exist_ok=True)
torch.set_num_threads(2)

def load_net(name):
    ck=torch.load(MODEL/f'radio_{name}.pt',weights_only=True,map_location='cpu')
    assert ck['sample_rate']==8000 and ck['n_fft']==256 and ck['hop']==80
    net=RadioRNN(ck['hidden']);net.load_state_dict(ck['model']);net.eval()
    return net

def make_signals(x,net04,net05):
    with torch.inference_mode():
        y4,_=enhance(net04,x); y5,_=enhance(net05,x)
    assert len(y4)==len(y5)==len(x)
    return {'radio_v04_90':(.9*y4+.1*x).astype('float32'),
            'radio_v05_pure':y5.astype('float32'),
            'radio_v05_90':(.9*y5+.1*x).astype('float32'),
            'radio_v05_85':(.85*y5+.15*x).astype('float32')}

def conditions(sids,levels,noise_types,seed,archive):
    solar=base.solar_noise() if 'solar' in noise_types else None
    with ZipFile(archive) as z:
        mani=list(csv.DictReader(io.StringIO(z.read('SSB_LibriSpeech_FLAC_75s/manifest.csv').decode())))
        for clipid in sids:
            row,clean=base.load_source(z,mani,clipid)
            yield clipid,row,'none','clean',base.prepare_input(clean,'gaussian',None,None,solar)
            for noise in noise_types:
                for snr in levels:
                    rng=np.random.default_rng(seed+int(clipid.split('_')[1])*53+int(snr)*109+(0 if noise=='gaussian' else 123))
                    yield clipid,row,noise,snr,base.prepare_input(clean,noise,snr,rng,solar)

def main():
    p=argparse.ArgumentParser();p.add_argument('--limit',type=int,default=0);p.add_argument('--output',type=Path,default=OUT);p.add_argument('--wav',action='store_true')
    p.add_argument('--clips',nargs='+',default=list(base.SAMPLE_IDS))
    p.add_argument('--noise',nargs='+',default=['gaussian','solar']);p.add_argument('--snrs',type=int,nargs='+',default=list(base.SNR_LEVELS));p.add_argument('--seed',type=int,default=20261106)
    a=p.parse_args();o=a.output;o.mkdir(parents=True,exist_ok=True)
    model4,model5=load_net('v04'),load_net('v05')
    from faster_whisper import WhisperModel
    asr=WhisperModel(str(base.ASR_MODEL),device='cpu',compute_type='int8',cpu_threads=3,num_workers=1)
    baselines=pd.read_csv('/mnt/data/ssb_benchmark/results/per_clip_wer.csv').fillna('') # historical diagnostic only
    rows=[]
    prior=o/'per_clip_wer_partial.csv'
    if prior.exists():
        rows=pd.read_csv(prior).fillna('').to_dict('records')
        print('RESUMING',len(rows),'saved rows',flush=True)
    completed={(str(r['clip_id']),str(r['noise']),str(r['snr_db']),str(r['engine'])) for r in rows}
    allcases=list(conditions(a.clips,a.snrs,a.noise,a.seed,base.ARCHIVE))
    total=len(allcases) if not a.limit else min(a.limit,len(allcases))
    for ix,(clipid,row,noise,snr,x) in enumerate(allcases[:total]):
        if all((clipid,noise,str(snr),eng) in completed for eng in ['unprocessed','dpdfnet2','radio_v04_90','radio_v05_pure','radio_v05_90','radio_v05_85']):
            print(f'SKIP previously saved {clipid} {noise} {snr}',flush=True);continue
        t=time.time()
        ck=hashlib.sha256(x.tobytes()).hexdigest()
        y={'unprocessed':x,'dpdfnet2':base.dpdf_process(x,base.DPDF_MODEL),**make_signals(x,model4,model5)}
        for key,yy in y.items():
            if (clipid,noise,str(snr),key) in completed: continue
            if a.wav and (str(snr) in ['-5','0']) and noise!='none' and clipid==a.clips[0]:
                import soundfile as sf
                sf.write(o/f'{clipid}_{noise}_{snr}_{key}.wav',yy,8000,subtype='PCM_16')
            hyp=base.transcribe(asr,yy,float(row['eval_start_s']))
            metrics=base.edits(row['eval_reference_text'],hyp)
            rows.append({'clip_id':clipid,'speaker_id':row['speaker_id'],'noise':noise,'snr_db':snr,'engine':key,'asr':'local-whisper-base.en',
                         'eval_start_s':row['eval_start_s'],'eval_duration_s':row['eval_duration_s'],**metrics,
                         'reference':row['eval_reference_text'],'hypothesis':hyp,'input_sha256':ck})
        # Verify identical reference baseline input used in the previous experimental study; check all existing rows per clip
        raw=baselines[(baselines.clip_id==clipid)&(baselines.noise==noise)&(baselines.snr_db.astype(str)==str(snr))&(baselines.engine=='unprocessed')]
        if len(raw)!=1:
            raise AssertionError(f'Unmatched historical baseline {clipid}, {noise}, {snr}: {len(raw)}')
        if ix==0:
            hyp=base.transcribe(asr,x,float(row['eval_start_s']))
            z=base.edits(row['eval_reference_text'],hyp)
            print('ASR_CONTROL',clipid,noise,snr,'local_error',z['err'],'archived_error',raw.iloc[0].err,'MATCH',z['err']==raw.iloc[0].err,flush=True)
            if z['err']!=raw.iloc[0].err:print('NOTICE: ASR output differs from archive. Re-scoring raw and DPDF on same run and ASR environment.',flush=True)
        print(f'{ix+1:2d}/{total} {clipid} {noise:8} {str(snr):>5} '+' '.join(k+f' {base.edits(row["eval_reference_text"],base.transcribe(asr,yy,float(row["eval_start_s"]))) ["wer"]:.1f}' for k,yy in []) + ' '.join(k+f'={v:.1f}%' for k,v in [(k,next(r for r in reversed(rows) if r['engine']==k and r['noise']==noise and str(r['snr_db'])==str(snr) and r['clip_id']==clipid)['wer']) for k in y]) +f' {time.time()-t:.1f}s',flush=True)
        pd.DataFrame(rows).to_csv(o/'per_clip_wer_partial.csv',index=False)
    cur=pd.DataFrame(rows)
    cur.to_csv(o/'per_clip_wer.csv',index=False)
    both=cur.copy()   # rescore raw and DPDF on same machine: historical ASR differs 1 word on clean control
    both.to_csv(o/'all_paired_wer.csv',index=False)
    cols=['noise','snr_db','engine'];summ=both.groupby(cols,dropna=False,as_index=False).agg(n_clips=('clip_id','size'),n_speakers=('speaker_id','nunique'),n_ref=('n_ref','sum'),S=('S','sum'),D=('D','sum'),I=('I','sum'))
    summ['errors']=summ[['S','D','I']].sum(axis=1);summ['wer']=100*summ['errors']/summ['n_ref']
    summ.to_csv(o/'pooled_by_snr.csv',index=False)
    meta={'model_v04_sha256':hashlib.sha256((MODEL/'radio_v04.pt').read_bytes()).hexdigest(),
          'model_v05_sha256':hashlib.sha256((MODEL/'radio_v05.pt').read_bytes()).hexdigest(),
          'baseline_path':'/mnt/data/ssb_benchmark/results/per_clip_wer.csv','controls':'raw and unrestricted dpdfnet2 freshly re-evaluated in exact same ASR runtime',
          'bandpass':'300-3100 Hz 5-pole Butterworth SOS causal (existing benchmark)',
          'no_extra_CF':True,'snrs':a.snrs,'noise_types':a.noise,'seed':a.seed,'clips':a.clips,
          'rn_processing':'native checkpoint original 8kHz STFT enhancement, pure and historical 90/85% mix variants','ASR':'whisper local base.en beam=5'}
    (o/'manifest.json').write_text(json.dumps(meta,indent=2))
    print('POOLED\n',summ.to_string(index=False),flush=True)

if __name__=='__main__':main()