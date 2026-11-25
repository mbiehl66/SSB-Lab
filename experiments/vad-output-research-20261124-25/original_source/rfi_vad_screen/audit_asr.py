import os
for k in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import sys,numpy as np,pandas as pd,scipy.signal as sg
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'deps'))
from faster_whisper import WhisperModel
def init():
 global model
 model=WhisperModel(str(R/'whisper'),device='cpu',compute_type='int8',cpu_threads=1,local_files_only=True)
def decode(x):
 seg,_=model.transcribe(sg.resample_poly(x,2,1).astype('float32'),language='en',beam_size=1,condition_on_previous_text=False,without_timestamps=True,max_new_tokens=48,vad_filter=False);return ' '.join(s.text.strip() for s in seg)
def audit(i):
 x=np.load(R/'noise'/f'{i:02}.npy');chunks=[]
 for a in range(0,len(x),8000*15):
  z=x[a:a+8000*15];z=z/max(np.sqrt(np.mean(z*z)),1e-8)*.05;chunks.append(decode(z))
 return dict(id=i,text=' | '.join(chunks))
if __name__=='__main__':
 import concurrent.futures as cf
 lo,hi=map(int,sys.argv[1:]);p=R/f'audit_{lo}_{hi}.csv'
 with cf.ProcessPoolExecutor(max_workers=4,initializer=init) as ex:
  out=[]
  for r in ex.map(audit,range(lo,hi)):
   out.append(r);pd.DataFrame(out).to_csv(p,index=False);print(r,flush=True)
