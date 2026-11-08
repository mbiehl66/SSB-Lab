import sys, json, time
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
from faster_whisper import WhisperModel
from run_compare import get_case,base
m=WhisperModel('/mnt/data/wdsp_eval/whisper',device='cpu',compute_type='int8',cpu_threads=2,num_workers=1)
clip='test_260_123286_0000'
output=[]
for snr in [-10,-7.5,-5,-2.5,0]:
 row,x,actual=get_case(clip,snr)
 y=resample_poly(x,2,1).astype('float32');y=y[round(float(row['eval_start_s'])*16000):]
 for beam in [1,5]:
  t=time.time()
  segments,_=m.transcribe(y,language='en',task='transcribe',beam_size=beam,temperature=0,condition_on_previous_text=False,vad_filter=False,word_timestamps=False)
  h=' '.join(s.text.strip() for s in segments)
  ed=base.edits(row['eval_reference_text'],h)
  d=dict(snr=snr,beam=beam,**ed,recognized=h,seconds=round(time.time()-t,2))
  output.append(d)
  print(f'{snr} beam{beam}: WER {d["wer"]:.2f}% insertions {d["I"]}, substitutions {d["S"]}, time {d["seconds"]}s',flush=True)
Path('/mnt/data/wdsp_eval/decoder_diagnostic.json').write_text(json.dumps(output,indent=2))