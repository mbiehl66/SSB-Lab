#!/usr/bin/env python3
"""ASR error floor on once-band-limited clean speech for each speaker."""
import csv
from pathlib import Path
import numpy as np
from scipy import signal
from faster_whisper import WhisperModel
from run_cap_tradeoff import ROOT,extract,load_speech,FS,START,WHISPER_DIR,edit_distance

def main():
    model=WhisperModel(str(WHISPER_DIR),device='cpu',compute_type='int8',cpu_threads=2)
    m=extract();rows=[]
    sos=signal.butter(4,[250,2950],btype='bandpass',fs=FS,output='sos')
    for speaker,info in m.items():
        x=signal.sosfiltfilt(sos,load_speech(info)).astype(np.float32)
        segments,_=model.transcribe(x[START:],language='en',beam_size=1,
         temperature=0,vad_filter=False,without_timestamps=True,
         condition_on_previous_text=False,max_new_tokens=128)
        hyp=' '.join(z.text.strip() for z in segments)
        e,w=edit_distance(info['reference'],hyp)
        rows.append(dict(cohort=info['cohort'],speaker=speaker,reference_words=w,errors=e,wer_pct=round(100*e/w,3),reference=info['reference'],hypothesis=hyp))
        print(speaker,e,w,flush=True)
    with (ROOT/'clean_wer.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0].keys());writer.writeheader();writer.writerows(rows)
if __name__=='__main__':main()