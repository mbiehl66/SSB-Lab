#!/usr/bin/env python3
"""Held-out paired WER against archived DPDF and stock RNNoise, unmodified SSB mixtures."""
import os,sys,csv,json,ctypes,argparse,hashlib
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
ROOT=Path(__file__).parent
sys.path.insert(0,'/mnt/data/rn_rnd');sys.path.insert(0,'/mnt/data/rnnoise_threeway')
from native_gain_experiment import load_dataset,solar_noise,prepare_input,ASR_MODEL,transcribe,edits
from faster_whisper import WhisperModel

class NativeRNNoise:
    def __init__(self,libpath):
        self.libpath=Path(libpath)
        self.dll=ctypes.CDLL(str(self.libpath))
        self.dll.rnnoise_create.argtypes=[ctypes.c_void_p];self.dll.rnnoise_create.restype=ctypes.c_void_p
        self.dll.rnnoise_destroy.argtypes=[ctypes.c_void_p];self.dll.rnnoise_destroy.restype=None
        self.dll.rnnoise_get_frame_size.argtypes=[];self.dll.rnnoise_get_frame_size.restype=ctypes.c_int
        self.dll.rnnoise_process_frame.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_float),ctypes.POINTER(ctypes.c_float)]
        self.dll.rnnoise_process_frame.restype=ctypes.c_float
        assert self.dll.rnnoise_get_frame_size()==480
    def process(self,x):
        x=np.asarray(x,np.float32);n=len(x)
        assert np.isfinite(x).all() and x.ndim==1
        x48=np.pad(resample_poly(x,6,1).astype(np.float32),(0,1440))
        x48=np.pad(x48,(0,(-len(x48))%480))
        pcm=np.rint(np.clip(x48,-1,1)*32767).astype(np.int16)
        state=self.dll.rnnoise_create(None)
        if not state:raise RuntimeError('Native RNNoise create failed')
        arr=[]
        try:
            for i in range(0,len(pcm),480):
                src=np.ascontiguousarray(pcm[i:i+480],np.float32)
                dst=np.empty(480,np.float32)
                self.dll.rnnoise_process_frame(state,dst.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),src.ctypes.data_as(ctypes.POINTER(ctypes.c_float)))
                arr.append(dst.astype(np.int16).astype(np.float32)/32768)
        finally:self.dll.rnnoise_destroy(state)
        a=np.concatenate(arr)[960:960+n*6]
        if len(a)!=n*6:raise RuntimeError('Incorrect delay correction')
        return resample_poly(a,1,6).astype(np.float32)[:n]

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--model',default=str(ROOT/'native_final/librnnoise_ssb.so'))
    p.add_argument('--speakers',type=int,nargs='+',default=[2277,7976])
    p.add_argument('--noises',nargs='+',default=['gaussian','solar'])
    p.add_argument('--snr',type=int,nargs='+',default=[-10,-5,0,5])
    p.add_argument('--output',default=str(ROOT/'evaluation.csv'))
    args=p.parse_args()
    m=NativeRNNoise(args.model)
    dataset=load_dataset(args.speakers,Path('/mnt/data/rn_rnd/temporal_v1/development/audio_cache'))
    solar=solar_noise()
    asr=WhisperModel(str(ASR_MODEL),device='cpu',compute_type='int8',cpu_threads=2,num_workers=1)
    previous={}
    with open('/mnt/data/rn_rnd/temporal_v2/holdout/observations.csv',newline='') as fp:
        for row in csv.DictReader(fp):
            previous[(row['clip_id'],row['noise'],row['snr_db'],row['config'])]=row
    out=Path(args.output)
    rows=list(csv.DictReader(open(out))) if out.exists() else []
    done={(r['clip_id'],r['noise'],str(r['snr_db'])) for r in rows}
    for meta,clean in dataset:
        for noise in args.noises:
            for snr in args.snr:
                key=(meta['clip_id'],noise,str(snr))
                if key in done:continue
                rng=np.random.default_rng(20261108+int(meta['speaker_id'])*53+snr*109+(0 if noise=='gaussian' else 123))
                mixed=prepare_input(clean,noise,snr,rng,solar)
                wav=m.process(mixed)
                assert len(wav)==len(mixed) and np.isfinite(wav).all()
                hyp=transcribe(asr,wav,float(meta['eval_start_s']))
                e=edits(meta['eval_reference_text'],hyp)
                base={c:previous[key+(c,)] for c in ['stock','dpdfnet2','raw']}
                row={'clip_id':key[0],'speaker_id':meta['speaker_id'],'noise':noise,'snr_db':snr,**e,
                     'stock_wer':float(base['stock']['wer']),'dpdf_wer':float(base['dpdfnet2']['wer']),'raw_wer':float(base['raw']['wer']),
                     'reference':meta['eval_reference_text'],'hypothesis':hyp,'model_sha256':hashlib.sha256(Path(args.model).read_bytes()).hexdigest()}
                rows.append(row);done.add(key)
                with open(out.with_suffix('.tmp'),'w',newline='') as fp:
                    w=csv.DictWriter(fp,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
                out.with_suffix('.tmp').replace(out)
                print(f"{key}: new RN WER={e['wer']:.2f}%  stock={base['stock']['wer']}%  DPDF={base['dpdfnet2']['wer']}%  S={e['S']} D={e['D']} I={e['I']}",flush=True)
    print('Complete',len(rows),flush=True)
if __name__=='__main__':main()