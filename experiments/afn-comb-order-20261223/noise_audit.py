import os,pathlib
os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',UCX_LOG_LEVEL='fatal')
from faster_whisper import WhisperModel
import scipy.io.wavfile as w
import numpy as np
from scipy.signal import welch
from scipy.stats import kurtosis
m=WhisperModel('model',device='cpu',compute_type='int8',cpu_threads=1,num_workers=1)
for p in pathlib.Path('input').glob('*.wav'):
 sr,x=w.read(p);x=x.astype('float32')/32768
 print(p.name,sr,x.shape,flush=True)
 for i in range(0,len(x),sr*10):
  y=x[i:i+sr*10];segs,_=m.transcribe(y,language='en',beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False)
  print(i/sr,[(round(s.start,1),round(s.end,1),round(s.no_speech_prob,2),round(s.avg_logprob,2),s.text) for s in segs],flush=True)
