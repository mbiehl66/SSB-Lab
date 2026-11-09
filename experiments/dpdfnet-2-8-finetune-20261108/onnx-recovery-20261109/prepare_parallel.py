#!/usr/bin/env python3
"""Resumable, threaded preprocessor for uploaded complete Opus sources."""
from pathlib import Path
import sys,zipfile,hashlib,json,concurrent.futures,time
import numpy as np
import subprocess
import os

sys.path.insert(0,'/mnt/data/dpdf_run_20261109')
from prepare import SR,ARCHIVES,split_speakers,decode_ffmpeg,ssb_bandpass,convert_noise
ROOT=Path(os.environ.get('SSB_INPUT_ROOT','/mnt/data'))
OUT=Path(os.environ.get('SSB_DATA_ROOT',str(Path(__file__).resolve().parent/'data')))
OUT.mkdir(exist_ok=True,parents=True)
idx={}
for archive_name in ARCHIVES:
 archive=ROOT/archive_name
 with zipfile.ZipFile(archive) as z:
  for member in z.namelist():
   if member.endswith('.opus'):
    if member in idx:raise ValueError('duplicate '+member)
    idx[member]=archive
train,val=split_speakers(idx)
entries=sorted(idx)

def item(mem):
 speaker=mem.split('/')[1]
 split='train' if speaker in train else 'val'
 archive=idx[mem]
 name=Path(mem).stem
 rel=f'clean/{split}/{name}.npy'
 target=OUT/rel;target.parent.mkdir(parents=True,exist_ok=True)
 with zipfile.ZipFile(archive) as z:raw=z.read(mem)
 # Skip only existing complete .npy arrays whose length and finite numbers are verified.
 if target.is_file():
  try:
   a=np.load(target,mmap_mode='r')
   if a.dtype==np.float32 and len(a)>=SR//3 and np.isfinite(a).all():
    return {'split':split,'speaker':speaker,'source':mem,'archive':archive.name,'path':rel,'samples':int(len(a)),'sha256':hashlib.sha256(raw).hexdigest()}
  except Exception:pass
 try:
  ff=subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-threads','1','-i','pipe:0','-ac','1','-ar','8000','-f','f32le','pipe:1'],input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15)
  if ff.returncode:raise RuntimeError(ff.stderr.decode(errors='replace')[:300])
  audio=ssb_bandpass(np.frombuffer(ff.stdout,dtype='<f4').copy())
 except (subprocess.TimeoutExpired,RuntimeError) as e:
  print('SKIPPED',mem,str(e)[:160],flush=True)
  return None
 if len(audio)<SR//3 or not np.isfinite(audio).all():return None
 peak=float(np.max(np.abs(audio)))
 if peak>.35:audio*=.35/peak
 tmp=target.with_name(target.name+'.tmp')
 with open(tmp,'wb') as f:np.save(f,audio)
 tmp.replace(target)
 return {'split':split,'speaker':speaker,'source':mem,'archive':archive.name,'path':rel,'samples':int(len(audio)),'sha256':hashlib.sha256(raw).hexdigest()}

t0=time.monotonic();data=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
 for i,r in enumerate(pool.map(item,entries),start=1):
  if r:data.append(r)
  if i%100==0:print('processed',i,'/',len(entries),'ok',len(data),'seconds',round(time.monotonic()-t0,1),flush=True)
noise=convert_noise(ROOT,OUT)
manifest={'schema':'ssb-dpdf-1','seed':20261107,'rate_hz':SR,'speech_band_hz':[280,3100],
 'train_speakers':sorted(train),'val_speakers':sorted(val),'speech':data,'noise':noise,
 'source_note':'Full Opus training archives; validation speakers and noise disjoint; dev/test clean excluded.'}
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2))
print('DONE',json.dumps({'speech':len(data),'train':sum(r['split']=='train' for r in data),'val':sum(r['split']=='val' for r in data),'noise':len(noise),'seconds':round(time.monotonic()-t0,1)}),flush=True)