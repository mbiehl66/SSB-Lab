"""Exploratory paired native RNNoise gain/pitch WER experiment, no app changes."""
import os,sys,csv,io,json,tarfile,time,argparse,ctypes
from pathlib import Path
import numpy as np,soundfile as sf
from scipy.signal import resample_poly
sys.path.insert(0,'/mnt/data/rnnoise_threeway')
from native_core import native_stock
from paired_baseline import solar_noise,prepare_input,dpdf_process,DPDF_MODEL,ASR_MODEL,edits,transcribe,write_csv
from faster_whisper import WhisperModel
ROOT=Path(__file__).resolve().parent
CONFIGS=[('stock',1,0,0,0,.6,.5,0,1),('soft-070',.7,0,0,0,.6,.5,0,1),('strong-140',1.4,0,0,0,.6,.5,0,1),('floor-016',1,.16,0,0,.6,.5,0,1),('voicefloor-025',1,0,.25,0,.3,.5,0,1),('strong-voicefloor',1.4,0,.25,0,.3,.5,0,1),('onsetfloor-045',1,0,0,.45,.6,.45,5,1),('pitch-half',1,0,0,0,.6,.5,0,.5),('pitch-off',1,0,0,0,.6,.5,0,0)]
class Controls:
 def __init__(self):
  self.dll=ctypes.CDLL(str(ROOT/'librn_gain_hook.so'))
  self.dll.rn_gain_set.argtypes=[ctypes.c_float]*6+[ctypes.c_int]
  self.dll.rn_pitch_set.argtypes=[ctypes.c_float]
  self.dll.rn_gain_stats.argtypes=[ctypes.POINTER(ctypes.c_ulong)]*2
 def set(self,row):
  name,power,floor,voice,onset,vad,threshold,frames,pitch=row
  self.dll.rn_gain_set(power,floor,voice,onset,vad,threshold,frames);self.dll.rn_pitch_set(pitch)
 def stats(self):
  a,b=ctypes.c_ulong(),ctypes.c_ulong()
  self.dll.rn_gain_stats(ctypes.byref(a),ctypes.byref(b));return a.value,b.value

def load_dataset(ids,cache):
 cache.mkdir(exist_ok=True,parents=True)
 mani=cache/'manifest.json'
 if mani.exists():
  m=json.loads(mani.read_text())
  if all((cache/f'{sid}.npy').exists() and str(sid) in m for sid in ids):return [(m[str(sid)],np.load(cache/f'{sid}.npy')) for sid in ids]
 out=[]
 with tarfile.open('/mnt/data/dev-clean.tar.gz','r:gz') as tar:
  members=tar.getmembers()
  for sid in ids:
   t=next(m for m in members if m.name.startswith(f'LibriSpeech/dev-clean/{sid}/') and m.name.endswith('.trans.txt'))
   refs={}
   for line in tar.extractfile(t).read().decode().splitlines():
    ident,txt=line.split(' ',1);refs[ident]=txt
   candidates=sorted([m for m in members if m.name.startswith(t.name.rsplit('/',1)[0]+'/') and m.name.endswith('.flac')],key=lambda q:q.name)
   clips=[];txts=[];fnames=[];duration=0
   for f in candidates:
    sig,rate=sf.read(io.BytesIO(tar.extractfile(f).read()),dtype='float32')
    name=f.name.rsplit('/',1)[-1][:-5]
    if name not in refs or not 4<=len(sig)/rate<=16:continue
    clips.append(resample_poly(sig,8000,rate).astype('float32'));txts.append(refs[name]);fnames.append(name)
    duration+=len(sig)/rate
    if len(clips)>=5 and duration>=35:break
   if len(clips)<4:raise RuntimeError('not enough files '+str(sid))
   w=np.concatenate([np.zeros(40000,np.float32)]+[piece for c in clips for piece in (c,np.zeros(1200,np.float32))]);ref=' '.join(txts)
   d=dict(clip_id=f'dev_{sid}',speaker_id=str(sid),eval_start_s=5.,eval_reference_text=ref,word_count=len(ref.split()),duration_s=len(w)/8000,source_files=fnames)
   np.save(cache/f'{sid}.npy',w);out.append((d,w))
  existing=json.loads(mani.read_text()) if mani.exists() else {}
  existing.update({str(x['speaker_id']):x for x,_ in out})
  mani.write_text(json.dumps(existing,indent=2))
 return out

def main(args):
 if not os.environ.get('LD_PRELOAD','').endswith('librn_gain_hook.so'):raise ValueError('Must LD_PRELOAD hook')
 out=Path(args.output);out.mkdir(exist_ok=True,parents=True)
 asr=WhisperModel(str(ASR_MODEL),device='cpu',compute_type='int8',cpu_threads=3,num_workers=1)
 source=load_dataset(args.speakers,out/'audio_cache')
 solar=solar_noise();ctl=Controls();results=out/'observations.csv'
 rows=list(csv.DictReader(results.open())) if results.exists() else []
 done={(v['clip_id'],v['noise'],str(v['snr_db']),v['config']) for v in rows}
 config=[c for c in CONFIGS if args.configs is None or c[0] in args.configs]
 for metadata,clean in source:
  for noise in args.noises:
   for snr in args.snr:
    rng=np.random.default_rng(20261108+int(metadata['speaker_id'])*53+snr*109+(0 if noise=='gaussian' else 123))
    mixed=prepare_input(clean,noise,snr,rng,solar)
    opts=[]
    if args.include_raw:opts.append(('raw',mixed,(0,0)))
    if args.include_dpdf:opts.append(('dpdfnet2',dpdf_process(mixed,DPDF_MODEL),(0,0)))
    for c in config:
     ctl.set(c);wave,vad=native_stock(mixed)
     opts.append((c[0],wave,ctl.stats()))
    for name,signal,(frames,onsets) in opts:
     key=(metadata['clip_id'],noise,str(snr),name)
     if key in done:continue
     hypothesis=transcribe(asr,signal,float(metadata['eval_start_s']))
     error=edits(metadata['eval_reference_text'],hypothesis)
     row={'clip_id':metadata['clip_id'],'speaker_id':metadata['speaker_id'],'noise':noise,'snr_db':snr,'config':name,**error,'native_changed_frames':frames,'onset_triggers':onsets,'reference':metadata['eval_reference_text'],'hypothesis':hypothesis}
     rows.append(row);write_csv(results,rows)
     print(metadata['clip_id'],noise,snr,name,f"WER={error['wer']:.2f}% S={error['S']} D={error['D']} I={error['I']}",flush=True)
  print('COMPLETE SPEAKER',metadata['speaker_id'],flush=True)
 print('COMPLETE',len(rows),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('--speakers',nargs='+',type=int,default=[2035,2086,2277,7976])
 p.add_argument('--noises',nargs='+',default=['gaussian','solar'])
 p.add_argument('--snr',nargs='+',type=int,default=[-5,0])
 p.add_argument('--configs',nargs='+',default=None)
 p.add_argument('--include-raw',action='store_true')
 p.add_argument('--include-dpdf',action='store_true')
 p.add_argument('--output',default=str(ROOT/'experiment'))
 main(p.parse_args())