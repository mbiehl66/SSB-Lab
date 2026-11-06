#!/usr/bin/env python3
"""Extract unfiltered noise and voice candidates from the exact uploaded MOV.

Requires ffmpeg, numpy, soundfile.  Does not certify noise as speech-free.
Usage: python extract_regions.py "ScreenRecording_11-05-2026 23-37-48_1.mov" --out output
"""
import argparse,hashlib,subprocess
from pathlib import Path
import numpy as np
import soundfile as sf

EXPECTED_SHA256="51b4cfbc562ca8ba12bcca792d7994b08e16ac6c7de5c95f430044214d3da963"
WINDOWS=(("noise_A",2,28),("speech",30,67),("noise_B",68,87))
FS=16000

def main():
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    p.add_argument("--out",type=Path,default=Path("receiver_audio_extracted"))
    args=p.parse_args()
    if hashlib.sha256(args.source.read_bytes()).hexdigest()!=EXPECTED_SHA256:
        raise ValueError("Incorrect source MOV SHA-256; do not reinterpret these timestamps")
    result=subprocess.run(
        ["ffmpeg","-nostdin","-v","error","-i",str(args.source),
         "-vn","-ar",str(FS),"-acodec","pcm_s16le","-f","s16le","-"],
        check=True,stdout=subprocess.PIPE)
    stereo=np.frombuffer(result.stdout,dtype="<i2").reshape(-1,2)
    if not np.array_equal(stereo[:,0],stereo[:,1]):
        raise ValueError("Decoded stereo channels are different")
    x=stereo[:,0];args.out.mkdir(parents=True,exist_ok=True)
    for name,start,end in WINDOWS:
        segment=x[start*FS:end*FS]
        assert len(segment)==(end-start)*FS
        dest=args.out/(name+".flac")
        sf.write(dest,segment,FS,subtype="PCM_16")
        print(name,hashlib.sha256(dest.read_bytes()).hexdigest(),dest)
if __name__=="__main__":
    main()
