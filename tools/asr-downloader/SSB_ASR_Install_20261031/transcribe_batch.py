#!/usr/bin/env python3
"""Fresh ASR on any folder of WAVs, preserving the October 31 evaluation settings."""
import argparse, csv, hashlib, json
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from faster_whisper import WhisperModel
from math import gcd

HERE = Path(__file__).resolve().parent

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("input", type=Path, help="Folder containing WAV files (recursively scanned)")
    ap.add_argument("--output", type=Path, default=Path("transcripts_fresh.csv"))
    ap.add_argument("--model", type=Path, default=HERE/"asr_model")
    args=ap.parse_args()
    files=sorted(args.input.rglob("*.wav"))
    if not files: raise SystemExit(f"No WAV files found in {args.input}")
    model=WhisperModel(str(args.model),device="cpu",compute_type="int8",cpu_threads=4)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=["file","sha256","sample_rate","transcript","language","asr_model","config"])
        writer.writeheader()
        for k,p in enumerate(files,1):
            audio,sr=sf.read(p,dtype="float32")
            if audio.ndim==2: audio=audio.mean(axis=1)
            g=gcd(int(sr),16000)
            audio=resample_poly(audio,16000//g,int(sr)//g).astype(np.float32)
            segments,info=model.transcribe(audio,language="en",beam_size=5,temperature=0,condition_on_previous_text=False,vad_filter=False)
            text=" ".join(s.text.strip() for s in segments).strip()
            rec={"file":str(p),"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"sample_rate":sr,
                 "transcript":text,"language":"en","asr_model":str(args.model),
                 "config":json.dumps({"cpu_threads":4,"device":"cpu","compute_type":"int8","beam_size":5,"temperature":0,"vad_filter":False,"condition_on_previous_text":False})}
            writer.writerow(rec); f.flush()
            print(f"{k}/{len(files)} {p.name}: {text}",flush=True)
    print("Saved",args.output)

if __name__ == "__main__": main()
