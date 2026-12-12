#!/usr/bin/env python3
"""Run in the installed Speech Lab Python environment. Read files only."""
import json, sys, wave
from pathlib import Path

def main():
    app=Path(sys.argv[1]); sys.path.insert(0,str(app))
    import numpy as np
    engines={}; errors={}
    try:
        from ssb.suppression.neural.vad_stream import GateVADStream
        class Probe(GateVADStream):
            def __init__(self):
                self.probs=[]; super().__init__()
            def on_probability(self,p):
                self.probs.append(float(p)); super().on_probability(p)
        engines['v12']=Probe()
    except Exception as e: errors['v12']=str(e)
    try:
        from ssb.suppression.neural.speech_vad import WebRtcVoiceDetector
        engines['webrtc']=WebRtcVoiceDetector(aggressiveness=2)
    except Exception as e: errors['webrtc']=str(e)
    if not engines: raise RuntimeError('Neither bundled V12 nor WebRTC VAD is available: '+str(errors))
    if sys.argv[2]=='--check':
        print(json.dumps({'engines':list(engines),'unavailable':errors})); return
    flags=[]
    with wave.open(sys.argv[2],'rb') as f:
        if (f.getframerate(),f.getnchannels(),f.getsampwidth())!=(48000,1,2): raise ValueError('Requires 48 kHz mono PCM16 AF')
        while True:
            raw=f.readframes(4800)
            if len(raw)!=9600: break
            x=np.frombuffer(raw,dtype='<i2').astype(np.float32)/32768
            if 'v12' in engines: engines['v12'].process(x)
            if 'webrtc' in engines: flags.extend(engines['webrtc'].process(x)['frames'])
    # Ignore detector startup (first second), not the stored audio.
    out={'engines':list(engines),'unavailable':errors,'screening_only':True}
    if 'v12' in engines:
        p=np.array(engines['v12'].probs[50:]);
        if not len(p): raise ValueError('Too short for VAD')
        out.update(v12_fraction_ge_050=float(np.mean(p>=.5)),v12_fraction_ge_083=float(np.mean(p>=.83)),v12_mean=float(np.mean(p)))
    if 'webrtc' in engines:
        if len(flags)<=50: raise ValueError('Too short for VAD')
        out['webrtc_speech_fraction']=float(np.mean(flags[50:]))
    print(json.dumps(out,allow_nan=False))
if __name__=='__main__': main()
