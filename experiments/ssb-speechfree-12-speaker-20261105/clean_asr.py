#!/usr/bin/env python3
"""Check recognizer's error floor on the clean bandlimited passage for each voice."""
import csv,argparse
from pathlib import Path
from faster_whisper import WhisperModel
from run_confirmatory import ROOT,speaker_source,make_mixture,START
from run_dpdf_asr import edit_distance

def main():
 p=argparse.ArgumentParser();p.add_argument('--whisper',default='/mnt/data/ssb_bandwidth_20261105/whisper_model');args=p.parse_args()
 out=ROOT/'results'/'clean_reference_wer.csv';model=WhisperModel(args.whisper,device='cpu',compute_type='int8',cpu_threads=3)
 with out.open('w',newline='') as h:
  wr=csv.DictWriter(h,fieldnames=['speaker','utterance_id','reference_words','errors','wer_pct','reference','hypothesis']);wr.writeheader()
  for folder in sorted(p for p in (ROOT/'source').iterdir() if p.is_dir()):
   uid,reference,speech=speaker_source(folder.name,ROOT/'source')
   clean,noise,x,measured=make_mixture(folder.name,speech,'white',0)
   segs,_=model.transcribe(clean[START:],language='en',beam_size=1,temperature=0,vad_filter=False,condition_on_previous_text=False,without_timestamps=True,max_new_tokens=128)
   hyp=' '.join(t.text.strip() for t in segs)
   e,w=edit_distance(reference,hyp)
   wr.writerow(dict(speaker=folder.name,utterance_id=uid,reference_words=w,errors=e,wer_pct=100*e/w,reference=reference,hypothesis=hyp));h.flush()
   print(folder.name,e,w,flush=True)
if __name__=='__main__':main()
