#!/usr/bin/env python3
"""Ground-truth digital-mode robustness pilot: audio-band AWGN, QSB, recorded HF.

Actual staged receivers, including experimental blind QPSK, decode project-
generated known-text transmissions. Monte Carlo seed and model are fixed.
SNR = pre-QSB wanted RMS power / audio-band background RMS power (200-3500Hz);
post-QSB power ratio is also measured. This is NOT Eb/N0, not a propagation
channel simulator, and the transmitter is NOT independent from SSB Lab.
Recorded W6IWI March WAV contains live on-air digital signals: label as
HF recorded interference, NEVER as noise-only. Freesound HF static previews
are lossy and subject to attribution; record exact download URL/sha.
No production DSP parameters altered or PTT enabled.
"""
from __future__ import annotations
import argparse, hashlib, json, math, re, sys
from pathlib import Path
import numpy as np
from rapidfuzz.distance import Levenshtein
from scipy.signal import butter, sosfiltfilt, resample_poly
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pydigi_vendor.transmit import psk_encode, rtty_encode
from pydigi_vendor.streaming import StreamingPSK
from pydigi_vendor.rtty_streaming import StreamingRTTY
from experimental_qpsk_blind_acquisition import BlindQPSKAcquirer
from benchmark_psk_filter_pilot import set_filter, read_real_noise
from benchmark_psk_freesound_preview import get_public_preview, load_mono

SR=48000
MODES={
 "BPSK31":("bpsk",31),"BPSK63":("bpsk",63),
 "QPSK31":("qpsk",31),"QPSK63":("qpsk",63),
 "RTTY":("rtty",45.45)
}
TEXT={
 "psk":"CQ CQ TEST DE VA3MQS 599 73 K RY TEST 12345",
 "rtty":"CQ CQ TEST DE VA3MQS 599 73 RYRY TEST"
}
NEARBY="QRZ QRZ DE W6ABC W6ABC CQ DX TEST 599 K"
WARN=re.compile(r"\n\[[BQ]PSK(?:31|63) caution:[^\]]+\]\n")
BAND=butter(4,[200,3500],fs=SR,btype="bandpass",output="sos")
SNR_LEVELS=(-15,-10,-5,0,5,10)
FADES=((0,0.0),(12,0.18),(24,0.33))  # peak-to-trough, Hz
SEED=260117

def band(x):
    return sosfiltfilt(BAND,np.asarray(x,dtype=np.float64))

def power(x):
    return float(np.mean(np.square(np.asarray(x,dtype=np.float64))))

def repeat_to(a,n):
    if a is None or not len(a):raise ValueError("Empty real recording")
    # Periodic extension is required ONLY if the source is shorter than TX.
    return np.resize(a,n) if len(a)<n else a[:n]

def fading(x,depth_db,rate_hz,phase_rad):
    if depth_db<=0:return x.copy()
    t=np.arange(len(x),dtype=np.float64)/SR
    # Smooth deterministic two-path-like amplitude QSB; 0..-depth dB.
    # This does not assert realistic Rayleigh fading or Doppler PSD.
    db=-depth_db*0.5*(1-np.cos(2*np.pi*rate_hz*t+phase_rad))
    return (np.asarray(x,dtype=np.float64)*np.power(10.0,db/20)).astype("float32")

def mix(wanted,background,db,fade_depth=0,rate=0,phase=0.7):
    raw=np.asarray(wanted,dtype=np.float64)
    qsb=fading(raw,fade_depth,rate,phase).astype(np.float64)
    bg=repeat_to(background,len(raw)).astype(np.float64)
    bg=band(bg)
    bg*=np.sqrt(power(band(raw))/max(power(bg),1e-18)/10**(db/10))
    y=qsb+bg
    # Global scalar normalization prevents clipping but preserves relative SNR.
    ymax=float(np.max(np.abs(y)))
    if ymax>0.9:y*=0.9/ymax
    post=10*np.log10(max(power(band(qsb)),1e-20)/max(power(bg),1e-20))
    return y.astype("float32"),round(float(post),3)

def draw_gaussian(n,seed):
    rng=np.random.default_rng(seed)
    return band(rng.standard_normal(n)).astype("float32")

def decode(x,mode,method,chunk=8192):
    mod,speed=MODES[mode]
    if mod=="rtty":
        rx=StreamingRTTY(tone_hz=1000,use_ita2=False)
    elif method=="blind":
        rx=BlindQPSKAcquirer(tone_hz=1000,speed=speed)
    else:
        rx=StreamingPSK(tone_hz=1000,modulation=mod,speed=speed)
        if method=="kaiser055":set_filter(rx,"kaiser_055")
    out=[rx.process(x[i:i+chunk]) for i in range(0,len(x),chunk)]
    if method=="blind":out.append(rx.finish())
    got=WARN.sub("","".join(out))
    return got,rx.diagnostics()

def run_case(rows,mode,label,x,reference,detail):
    mod,speed=MODES[mode]
    methods=("nominal",) if mod=="rtty" else (
        ("nominal","blind") if mod=="qpsk" else ("nominal","kaiser055"))
    for method in methods:
        out,stat=decode(x,mode,method)
        ed=Levenshtein.distance(reference,out) if reference is not None else None
        row=dict(mode=mode,method=method,condition=label,
                 source_chars=len(reference) if reference is not None else None,
                 decoded_chars=len(out),edit_distance=ed,
                 cer=round(ed/len(reference),6) if reference is not None else None,
                 false_chars=len(out) if reference is None else None,
                 acquisition=stat.get("blind_acquired"),
                 acquisition_hz=stat.get("estimated_offset_hz"),
                 framing_errors=stat.get("errors"),decoded_excerpt=repr(out[:95]),
                 **detail)
        rows.append(row)
        print("QSB_AWGN_RESULT "+json.dumps(row),flush=True)

def read_wav(path,offset_s=100,duration_s=50):
    import soundfile as sf
    with sf.SoundFile(path) as f:
        f.seek(min(round(offset_s*f.samplerate),max(0,len(f)-round(duration_s*f.samplerate))))
        data=f.read(round(duration_s*f.samplerate),dtype="float32",always_2d=True).mean(axis=1)
        sr=f.samplerate
    if sr!=SR:
        g=math.gcd(int(sr),SR)
        data=resample_poly(data,SR//g,int(sr))
    if len(data)<SR:raise ValueError("Recorded interference sample too short")
    return np.asarray(data,dtype=np.float32)

def main():
    a=argparse.ArgumentParser()
    a.add_argument("--mode",choices=MODES,required=True)
    a.add_argument("--recorded-rtty",type=Path,required=True)
    a.add_argument("--out",type=Path,required=True)
    a.add_argument("--preview-static",action="store_true")
    opts=a.parse_args()
    mode=opts.mode;mod,speed=MODES[mode]
    ref=TEXT["rtty" if mod=="rtty" else "psk"]
    wanted=(rtty_encode(ref,tone_hz=1000) if mod=="rtty" else
            psk_encode(ref,modulation=mod,speed=speed,tone_hz=1000))
    rng=np.random.default_rng(SEED+int(round(speed))+(500 if mod=="qpsk" else 0))
    recorded=read_real_noise(opts.recorded_rtty,start=600,duration=30)
    print('QSB_AWGN_SOURCE_W6IWI '+json.dumps({'decoded_samples':len(recorded),'sr':SR}),flush=True)
    sha=hashlib.sha256(opts.recorded_rtty.read_bytes()).hexdigest()
    if sha!="2902cb613d86e93c6faa5c1dad6b0e9ce6bd73b230289689e8b5d2ebfab29ba6":
        raise ValueError("W6IWI source SHA mismatch "+sha)
    sources={"w6iwi_recorded_interference":{
        "url":"https://w6iwi.org/rtty/audio/websdr_recording_2022-03-15T05_45_16Z_7086.0kHz.wav",
        "sha256":sha,"contains_transmissions":True,"window_from_s":600}}
    static=None
    if opts.preview_static:
        try:
            link="https://freesound.org/people/CZghost/sounds/840209/"
            p=get_public_preview("hf_radio_static",link)
            if p:
                static=load_mono(p,0,26)
                sources["freesound_hf_static_preview"]={"url":link,
                     "sha256":hashlib.sha256(Path(p).read_bytes()).hexdigest(),
                     "lossy_public_preview":True,"licence":"CC BY 4.0; credit CZghost"}
        except Exception as exc:
            sources["freesound_hf_static_preview"]={"unavailable":str(exc)}
    rows=[]
    clean_detail={"snr_db_pre_qsb":None,"snr_db_post_qsb":None,
                  "qsb_depth_db":0,"qsb_hz":0,"seed":None,"background":"none"}
    run_case(rows,mode,"clean",wanted,ref,clean_detail)
    base_noise=draw_gaussian(len(wanted),SEED+int(round(speed)))
    for depth,rate in FADES:
        for snr in SNR_LEVELS:
            # Same fixed noise realization across SNRs, identical for all
            # receiver candidates, unbiased independent of transmitted text.
            x,post=mix(wanted,base_noise,snr,fade_depth=depth,rate=rate)
            run_case(rows,mode,f"awgn_{snr:+d}_qsb_{depth}db",
                x,ref,{"snr_db_pre_qsb":snr,"snr_db_post_qsb":post,
                       "qsb_depth_db":depth,"qsb_hz":rate,
                       "seed":SEED+int(round(speed)),"background":"filtered_gaussian"})
    for kind,noise,levels in (
        ("recorded_rtty_interference",recorded,(-10,0,5)),
        ("freesound_hf_static_preview",static,(-10,-5,0,5))):
        if noise is None:continue
        for depth,rate in ((0,0),(12,0.18)):
            for snr in levels:
                x,post=mix(wanted,noise,snr,fade_depth=depth,rate=rate)
                run_case(rows,mode,f"{kind}_{snr:+d}_qsb_{depth}",
                    x,ref,{"snr_db_pre_qsb":snr,"snr_db_post_qsb":post,
                           "qsb_depth_db":depth,"qsb_hz":rate,
                           "seed":None,"background":kind})
    # Nearby independent digital signal is QRM, not Gaussian noise.
    if mod!="rtty":
        for sep in (30,50):
            adjacent=psk_encode(NEARBY,modulation=mod,speed=speed,tone_hz=1000+sep)
            for depth,rate in ((0,0),(12,0.18)):
                adj=repeat_to(adjacent,len(wanted))
                x,post=mix(wanted,adj,-6,fade_depth=depth,rate=rate)
                run_case(rows,mode,f"adjacent_{sep}hz_plus6db_qsb_{depth}",
                    x,ref,{"snr_db_pre_qsb":-6,"snr_db_post_qsb":post,
                           "qsb_depth_db":depth,"qsb_hz":rate,
                           "seed":None,"background":f"nearby_same_mode_{sep}hz"})
        # QPSK frequency acquisition stress during AWGN and QSB.
        for off in (-5,5):
            tx=psk_encode(ref,modulation=mod,speed=speed,tone_hz=1000+off)
            x,post=mix(tx,draw_gaussian(len(tx),SEED+int(round(speed))),0,
                       fade_depth=12,rate=0.18)
            run_case(rows,mode,f"offset_{off:+d}hz_awgn_0_qsb_12",
                x,ref,{"snr_db_pre_qsb":0,"snr_db_post_qsb":post,
                       "qsb_depth_db":12,"qsb_hz":0.18,
                       "seed":SEED+int(round(speed)),"background":"filtered_gaussian",
                       "actual_offset_hz":off})
    # Explicit negative controls, no true transmitted characters.
    for nlabel,noise in (("awgn_only",base_noise),
                         ("w6iwi_recorded_interference_only",recorded),
                         ("freesound_static_only",static)):
        if noise is None:continue
        neg=repeat_to(noise,SR*6)
        run_case(rows,mode,nlabel,neg,None,{"snr_db_pre_qsb":None,
                 "snr_db_post_qsb":None,"qsb_depth_db":0,"qsb_hz":0,
                 "seed":None,"background":nlabel})
    out={"scope":"exploratory known-text modem TX+RX robustness, no production modifications",
         "reference":ref,"interferer_text":NEARBY,"seed":SEED,
         "snr_definition":"200-3500Hz audio-band RMS, pre-QSB unless otherwise stated; NOT Eb/N0",
         "qsb_model":"sinusoidal attenuation with fixed phase 0.7 radians, no stochastic multipath",
         "transmitter_independence":False,
         "recorded_source_caveat":"W6IWI March recording includes an on-air RTTY transmission; used as HF interference rather than noise-only",
         "sources":sources,"rows":rows}
    opts.out.parent.mkdir(parents=True,exist_ok=True)
    opts.out.write_text(json.dumps(out,indent=2))
    print("QSB_AWGN_SUMMARY "+json.dumps({"mode":mode,"rows":len(rows),
          "methods":list(set(r["method"] for r in rows)),
          "source_types":list(sources),"out":str(opts.out)}),flush=True)

if __name__=="__main__":main()
