#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional speech-neural-suppression versus digital-symbol accuracy pilot.

Test *actual* SSB Lab neural_stream.StreamBackend implementation when
dependencies/models are installed, not guessed attenuation factors.
The app's model implementations operate at 48k, 20ms output packets.
RNNoise pretrained speech model, not a radio-trained waveform model.
DPDFNet-8 8kHz is the currently configured app model, NOT the user's
uploaded DPDFNet-2 weights; record this mismatch explicitly.

Any package/model unavailability is recorded as not_tested; do not use
an identity/waveform substitute or treat results as zero CER.
"""
from __future__ import annotations
import argparse,hashlib,importlib.metadata,json,sys,time
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from neural_stream import StreamBackend,SAMPLE_RATE,PACKET_SIZE,installed_models
from benchmark_digital_noise_suppressors_20261122 import synth,decode,TX_TEXTS,RTTY_TEXTS
from benchmark_digital_awgn_qsb_20261121 import draw_gaussian,mix
from benchmark_psk_filter_pilot import read_real_noise
from rapidfuzz.distance import Levenshtein

SR=48000
SRC_SHA="2902cb613d86e93c6faa5c1dad6b0e9ce6bd73b230289689e8b5d2ebfab29ba6"

def enhanced(x,engine):
    backend=StreamBackend(engine,packet_ms=20,model_variant="pretrained")
    try:
        x=np.asarray(x,np.float32)
        pad=(-len(x))%PACKET_SIZE
        z=np.pad(x,(0,pad))
        frames=[]
        for k in range(0,len(z),PACKET_SIZE):
            frames.append(backend.process(z[k:k+PACKET_SIZE]))
        y=np.concatenate(frames)[:len(x)]
        return np.asarray(y,np.float32),dict(peak=backend.model_peak,
             startup_padding=backend.startup_padding,
             post_start_underflows=backend.post_start_underflows)
    finally:
        backend.close()

def main():
    a=argparse.ArgumentParser()
    a.add_argument("--mode",choices=("BPSK31","BPSK63","QPSK31","QPSK63","RTTY"),required=True)
    a.add_argument("--engine",choices=("rnnoise","dpdfnet"),required=True)
    a.add_argument("--hf",type=Path,required=True)
    a.add_argument("--out",type=Path,required=True)
    args=a.parse_args()
    sha=hashlib.sha256(args.hf.read_bytes()).hexdigest()
    if sha!=SRC_SHA:raise RuntimeError("HF source hash mismatch")
    hf=read_real_noise(args.hf,start=180,duration=30)
    checks=installed_models()
    payload=dict(mode=args.mode,engine=args.engine,source_sha256=sha,
                 source_hf_window_s=[180,210],model_status=checks,
                 selected_model=("RNNoise pretrained generic speech at 48kHz" if args.engine=="rnnoise"
                                 else "DPDFNet-8 8kHz speech, NOT user supplied DPDFNet-2 8kHz ONNX"),
                 exact_user_neural_model_tested=False,
                 filters="actual app neural_stream StreamBackend, stateful 20ms packets",
                 rows=[],unavailable=None,
                 caveats=["Project self-generated TX/RX; two short texts/seeds",
                          "HF interference contains on-air transmissions",
                          "Speech neural enhancer may remove narrowband PSK/RTTY content",
                          "Linux runner not Mac audio callback; model version tracked",
                          "SNR is pre-QSB audio-band RMS, NOT Eb/N0"])
    )
    try:
        for rep in range(2):
            ref=(RTTY_TEXTS if args.mode=="RTTY" else TX_TEXTS)[rep]
            seed=91077+rep*1091
            wanted=synth(ref,args.mode,1000)
            base=draw_gaussian(len(wanted),seed)
            examples=[("clean",wanted,None,0)]
            for label,bg,snr,depth in [
                ("gauss_-5",base,-5,0),
                ("gauss_0_qsb12",base,0,12),
                ("recorded_hf_0",hf,0,0),
            ]:
                obs,post=mix(wanted,bg,snr,fade_depth=depth,rate=.18)
                examples.append((label,obs,snr,depth))
            for label,x,snr,fade in examples:
                for method in ("raw","neural"):
                    t=time.perf_counter()
                    y=x if method=="raw" else enhanced(x,args.engine)[0]
                    filter_s=time.perf_counter()-t
                    out,diag,rx_s=decode(y,args.mode)
                    ed=Levenshtein.distance(ref,out)
                    row=dict(mode=args.mode,engine=args.engine,
                             method=method,rep=rep,seed=seed,case=label,
                             true_audio_snr_pre_qsb=snr,qsb_db=fade,
                             source_chars=len(ref),decoded_chars=len(out),
                             cer=round(ed/len(ref),6),decoded_excerpt=repr(out[:95]),
                             filter_seconds=round(filter_s,3),
                             decoder_seconds=round(rx_s,3),
                             realtime_factor=round((filter_s+rx_s)/(len(x)/SR),3))
                    payload["rows"].append(row)
                    print("NEURAL_DIGITAL_TRIAL "+json.dumps(row),flush=True)
    except Exception as e:
        payload["unavailable"]=str(type(e).__name__)+": "+str(e)[:400]
        print("NEURAL_DIGITAL_UNAVAILABLE "+json.dumps(dict(mode=args.mode,
              engine=args.engine,error=payload["unavailable"])),flush=True)
    finally:
        args.out.parent.mkdir(parents=True,exist_ok=True)
        args.out.write_text(json.dumps(payload,indent=2))
    rows=payload["rows"]
    if payload["unavailable"]:
        print("NEURAL_DIGITAL_SUMMARY "+json.dumps(dict(mode=args.mode,
          engine=args.engine,available=False,rows=len(rows),error=payload["unavailable"])),flush=True)
    else:
        summaries={m:round(float(np.mean([r["cer"] for r in rows if r["method"]==m])),6)
                   for m in ("raw","neural")}
        print("NEURAL_DIGITAL_SUMMARY "+json.dumps(dict(mode=args.mode,
          engine=args.engine,available=True,rows=len(rows),
          mean_cer=summaries)),flush=True)


if __name__=="__main__":main()
