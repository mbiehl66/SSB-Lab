#!/usr/bin/env python3
"""Replay the exploratory 5-speaker receiver-hiss experiment.

Reproduces fixed settings, exact source utterances, and per-speaker resumable CSV.
Requires the extracted dev-clean source, original noise_A.flac, Whisper base.en,
DPDF 8-kHz ONNX, and the sibling ssb-bandwidth-robustness experiment code.
No settings are selected from these results; noise-only acceptance is provisional.
"""
from __future__ import annotations
import argparse,csv,sys
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy import signal
from faster_whisper import WhisperModel

FREQUENCY_LOW,FREQUENCY_HIGH=250,2850
FS,START=16000,12*16000
CHAPTERS={"652":"129742","1272":"135031","1919":"142785",
          "1993":"147149","2428":"83699"}
SNRS=(-5.0,0.0,5.0)
METHODS=("raw","cf_low","cf_strong","direct20","low20")
FIELDS=("speaker","target_id","snr_db","noise_id","method",
        "reference_words","errors","wer_pct","si_sdr_db",
        "noise_only_attenuation_db","dpdf_delay_samples","reference","hypothesis")

def rms(x):
    return float(np.sqrt(np.mean(np.asarray(x,dtype=np.float64)**2)))

def case(corpus,speaker,chapter):
    path=Path(corpus)/speaker/chapter
    ref={a.split(" ",1)[0]:a.split(" ",1)[1]
         for a in (path/(speaker+"-"+chapter+".trans.txt")).read_text().splitlines()}
    audios=sorted(path.glob("*.flac"))
    eligible=[p for p in audios if 8.0<=sf.info(p).duration<=11.2]
    if not eligible:raise ValueError("No eligible scored passage: "+speaker)
    target=eligible[0]
    scored,sr=sf.read(target,dtype="float32")
    if sr!=FS:raise ValueError("LibriSpeech requires 16 kHz")
    warm=[]
    for src in audios:
        if src!=target:
            z,s=sf.read(src,dtype="float32")
            if s!=FS:raise ValueError("Wrong warm-up rate")
            warm.append(z)
        if sum(map(len,warm))>=FS*10:break
    warm=np.concatenate(warm)[:10*FS]
    if len(warm)!=10*FS:raise ValueError("Warm-up too short")
    return target.stem,ref[target.stem],np.r_[
        np.zeros(2*FS,dtype="float32"),warm,scored]

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--corpus",required=True,help="Extracted LibriSpeech/dev-clean")
    ap.add_argument("--noise-file",required=True,help="Unprocessed noise_A.flac")
    ap.add_argument("--dpdf-onnx",required=True)
    ap.add_argument("--whisper-model",required=True)
    ap.add_argument("--out",required=True,help="Directory for per-speaker CSV checkpoints")
    ap.add_argument("--speaker",choices=list(CHAPTERS),help="Run only one speaker")
    args=ap.parse_args()
    out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    tools_dir=Path(__file__).resolve().parents[1]/"ssb-bandwidth-robustness-20261105"
    sys.path.insert(0,str(tools_dir))
    from run_dpdf_asr import infer_dpdf,suppression_floor,edit_distance
    from measure_cf import cf,si_sdr
    noise,sr=sf.read(args.noise_file,dtype="float32")
    if sr!=FS or noise.ndim!=1:raise ValueError("Use 16 kHz mono original receiver noise")
    if len(noise)!=26*FS:raise ValueError("Expected 26 s candidate 2–28 s")
    whisper=WhisperModel(args.whisper_model,device="cpu",compute_type="int8",cpu_threads=3)
    bandpass=signal.butter(4,[FREQUENCY_LOW,FREQUENCY_HIGH],
                           fs=FS,btype="bandpass",output="sos")
    for speaker,chapter in CHAPTERS.items():
        if args.speaker and speaker!=args.speaker:continue
        dest=out/("pilot_"+speaker+".csv")
        done=set()
        if dest.exists():
            with dest.open(newline="") as h:
                done={(v["speaker"],v["snr_db"],v["method"])
                      for v in csv.DictReader(h)}
        uid,ref,source=case(args.corpus,speaker,chapter)
        clean=signal.sosfiltfilt(bandpass,source).astype("float32")
        raw_noise=noise[:len(clean)]
        if len(raw_noise)!=len(clean):raise ValueError("Target exceeds noise excerpt")
        with dest.open("a",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=FIELDS)
            if f.tell()==0:writer.writeheader()
            for snr in SNRS:
                k=rms(clean[START:])/rms(raw_noise[START:])*10**(-snr/20)
                scaled_noise=(k*raw_noise).astype("float32")
                mixture=clean+scaled_noise
                gain=min(1.,.85/(np.max(abs(mixture))+1e-9))
                x=(mixture*gain).astype("float32")
                c=(clean*gain).astype("float32")
                n=(scaled_noise*gain).astype("float32")
                measured=20*np.log10(rms(c[START:])/rms(n[START:]))
                assert abs(measured-snr)<.0002
                low=cf(x,(0,10,45))
                strong=cf(x,(5,30,65))
                signals={"raw":(x,None),"cf_low":(low,None),"cf_strong":(strong,None)}
                for name,inp in (("direct20",x),("low20",low)):
                    if (speaker,str(snr),name) in done:continue
                    enhanced,delay=infer_dpdf(inp,args.dpdf_onnx)
                    signals[name]=(suppression_floor(inp,enhanced,20),delay)
                for name in METHODS:
                    key=(speaker,str(snr),name)
                    if key in done:continue
                    y,delay=signals[name]
                    segments,_=whisper.transcribe(
                        y[START:],language="en",beam_size=1,temperature=0,
                        vad_filter=False,condition_on_previous_text=False,
                        without_timestamps=True,max_new_tokens=128)
                    hyp=" ".join(s.text.strip() for s in segments)
                    errors,words=edit_distance(ref,hyp)
                    noise_atten=20*np.log10((rms(x[:2*FS])+1e-15)/
                                               (rms(y[:2*FS])+1e-15))
                    writer.writerow(dict(speaker=speaker,target_id=uid,snr_db=snr,
                        noise_id="noise_A_2_28s",method=name,reference_words=words,
                        errors=errors,wer_pct=round(100*errors/words,4),
                        si_sdr_db=round(si_sdr(c[START:],y[START:]),3),
                        noise_only_attenuation_db=round(noise_atten,3),
                        dpdf_delay_samples="" if delay is None else delay,
                        reference=ref,hypothesis=hyp))
                    f.flush()
                    done.add(key)
                    print(speaker,snr,name,errors,words,flush=True)
if __name__=="__main__":
    main()
