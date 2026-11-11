import csv, io, json, ctypes, hashlib, subprocess, pathlib, re, time
import numpy as np
from scipy.signal import resample_poly
from faster_whisper import WhisperModel
ROOT=pathlib.Path('work/gaussian_eval')
DATA=ROOT/'audio/SSB_LibriSpeech_FLAC_75s'
MODEL=ROOT/'whisper_model'
LIB_TRAIN=ROOT/'ssb_model/librnnoise_ssb.so/native_final/librnnoise_ssb.so'
LIB_STOCK=ROOT/'stock_pkg/pyrnnoise-0.4.5.data/purelib/pyrnnoise/librnnoise.so'
class RN:
 def __init__(self,path):
  self.lib=ctypes.CDLL(str(path.resolve()))
  self.lib.rnnoise_create.argtypes=[ctypes.c_void_p];self.lib.rnnoise_create.restype=ctypes.c_void_p
  self.lib.rnnoise_destroy.argtypes=[ctypes.c_void_p];self.lib.rnnoise_destroy.restype=None
  self.lib.rnnoise_get_frame_size.argtypes=[];self.lib.rnnoise_get_frame_size.restype=ctypes.c_int
  self.lib.rnnoise_process_frame.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_float),ctypes.POINTER(ctypes.c_float)]
  self.lib.rnnoise_process_frame.restype=ctypes.c_float
  assert self.lib.rnnoise_get_frame_size()==480
 def process(self,x):
  x=np.asarray(x,dtype=np.float32)
  x48=np.pad(resample_poly(x,6,1).astype(np.float32),(0,1440)); x48=np.pad(x48,(0,(-len(x48))%480))
  pcm=np.rint(np.clip(x48,-1,1)*32767).astype(np.int16)
  st=self.lib.rnnoise_create(None)
  if not st: raise RuntimeError('model init failure')
  out=[]
  try:
   for i in range(0,len(pcm),480):
    src=np.ascontiguousarray(pcm[i:i+480],np.float32);dst=np.empty(480,np.float32)
    self.lib.rnnoise_process_frame(st,dst.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),src.ctypes.data_as(ctypes.POINTER(ctypes.c_float)))
    out.append(dst.astype(np.int16).astype(np.float32)/32768)
  finally:self.lib.rnnoise_destroy(st)
  y=np.concatenate(out)[960:960+len(x)*6]
  return resample_poly(y,1,6).astype(np.float32)[:len(x)]
def load_audio(path):
 p=subprocess.run(['ffmpeg','-v','error','-i',str(path),'-f','f32le','-ac','1','-ar','16000','pipe:1'],capture_output=True,check=True)
 x=np.frombuffer(p.stdout,dtype='<f4').copy()
 return resample_poly(x,1,2).astype(np.float32)
def norm(s):return re.sub(r'[^A-Z0-9\']+',' ',s.upper()).split()
def score(ref,hyp):
 a=norm(ref);b=norm(hyp);d=list(range(len(b)+1))
 for i,w in enumerate(a,1):
  nd=[i]
  for j,v in enumerate(b,1):nd.append(min(nd[-1]+1,d[j]+1,d[j-1]+(w!=v)))
  d=nd
 return dict(ref_words=len(a),errors=d[-1],wer=100*d[-1]/max(1,len(a)))
manifest=list(csv.DictReader(open(DATA/'manifest.csv',newline='')))
bounds=list(csv.DictReader(open(DATA/'utterance_boundaries.csv',newline='')))
ids=['test_260_123286_0000','test_3729_6852_0000']
metadata={r['clip_id']:r for r in manifest if r['clip_id'] in ids}
segments={}
for id in ids:
 r=metadata[id]; ev=float(r['eval_start_s']); chosen=[x for x in bounds if x['clip_id']==id and x['scored']=='1' and float(x['start_s'])>=ev]
 chosen.sort(key=lambda x:float(x['start_s']))
 selected=[]
 for x in chosen:
  selected.append(x)
  if float(x['end_s'])-ev>=30:break
 start=float(selected[0]['start_s']); end=float(selected[-1]['end_s']); ref=' '.join(x['reference_text'] for x in selected)
 p=DATA/r['relative_path']; clean=load_audio(p)
 segments[id]=(r,clean,start,end,ref)
 print(id,'selected',start,end,'duration',end-start,'words',len(norm(ref)),flush=True)
# Reproducible Gaussian noise: calibrate by clean scored interval RMS, same noise realization for all paths.
rngbase=20261108
levels=[-10,-5,0,5]
model=WhisperModel(str(MODEL),device='cpu',compute_type='int8',cpu_threads=4,num_workers=1)
models={'stock':RN(LIB_STOCK),'trained':RN(LIB_TRAIN)}
rows=[]
for id,(meta,clean,start,end,ref) in segments.items():
 a=round(start*8000);b=round(end*8000); sig=clean[a:b]
 rms=np.sqrt(np.mean(sig.astype(np.float64)**2))
 for snr in levels:
  rng=np.random.default_rng(rngbase+int(meta['speaker_id'])*53+snr*109)
  noise=rng.standard_normal(len(clean)).astype(np.float32)
  nr=np.sqrt(np.mean(noise[a:b].astype(np.float64)**2)); noise*=rms/nr*(10**(-snr/20))
  mix=(clean+noise).astype(np.float32)
  measured=20*np.log10(np.sqrt(np.mean(clean[a:b].astype(np.float64)**2))/np.sqrt(np.mean((noise[a:b]).astype(np.float64)**2)))
  for name in ['raw','stock','trained']:
   t0=time.time(); y=mix if name=='raw' else models[name].process(mix)
   clip=resample_poly(y[a:b],2,1).astype(np.float32)
   segs,info=model.transcribe(clip,language='en',beam_size=5,vad_filter=False,condition_on_previous_text=False)
   hyp=' '.join(s.text.strip() for s in segs)
   sc=score(ref,hyp)
   row={'clip_id':id,'speaker_id':meta['speaker_id'],'snr_db':snr,'measured_snr_db':round(float(measured),3),'condition':name,**sc,'reference':ref,'hypothesis':hyp}
   rows.append(row)
   out=ROOT/'gaussian_asr_results.csv'
   with open(out,'w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
   print(f"{id} {snr:+} {name}: WER={sc['wer']:.1f}% ({sc['errors']}/{sc['ref_words']}) t={time.time()-t0:.1f}s",flush=True)
# aggregate by SNR and condition
for snr in levels:
 for name in ['raw','stock','trained']:
  rr=[x for x in rows if x['snr_db']==snr and x['condition']==name]
  e=sum(x['errors'] for x in rr); n=sum(x['ref_words'] for x in rr)
  print('POOLED',snr,name,round(100*e/n,2),e,n,flush=True)
