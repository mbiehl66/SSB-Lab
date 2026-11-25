#!/usr/bin/env python3
"""Record level and spectrum summaries before/after the IC-7300 IF demodulator."""
import argparse,json,time
from pathlib import Path
import numpy as np
import sounddevice as sd
from scipy.signal import welch
from ssb.radio_server.dsp import Receiver


def db(x):return round(20*np.log10(max(float(x),1e-12)),3)


def band_rms(f,p,lo,hi):
    m=(f>=lo)&(f<hi)
    return float(np.sqrt(np.sum(p[m])*(f[1]-f[0]))) if np.any(m) else 0.


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--device',type=int,required=True);p.add_argument('--seconds',type=float,default=10);p.add_argument('--sideband',choices=('usb','lsb'),default='usb');p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    chunks=[];ages=[];overflows=0
    def cb(indata,frames,timing,status):
        nonlocal overflows
        chunks.append(indata[:,0].copy());overflows+=bool(status.input_overflow)
        if timing.inputBufferAdcTime>0:
            age=timing.currentTime-timing.inputBufferAdcTime
            if 0<=age<=2:ages.append(age*1000)
    stream=sd.InputStream(device=a.device,channels=1,samplerate=48000,blocksize=512,dtype='float32',latency='low',callback=cb)
    stream.start();reported=stream.latency*1000;time.sleep(a.seconds);stream.stop();stream.close()
    raw=np.concatenate(chunks) if chunks else np.empty(0,dtype=np.float32)
    af=Receiver('if',12000,a.sideband).process(raw).astype(np.float32) if len(raw) else raw
    trim=max(0,int(.2*48000));raw=raw[trim:];af=af[trim:]
    f,powr=welch(raw,fs=48000,nperseg=min(16384,len(raw)),scaling='density')
    fa,pa=welch(af,fs=48000,nperseg=min(16384,len(af)),scaling='density')
    out={'device':sd.query_devices(a.device)['name'],'device_index':a.device,'sample_rate_hz':48000,'seconds_requested':a.seconds,'configured_sideband':a.sideband,
         'samples':len(raw),'reported_input_latency_ms':reported,'adc_to_callback_ms':{'p50':round(float(np.median(ages)),3),'p95':round(float(np.percentile(ages,95)),3),'p99':round(float(np.percentile(ages,99)),3)},
         'input_overflows':overflows,'raw_adc_rms_dbfs':db(np.sqrt(np.mean(raw.astype(np.float64)**2))),
         'raw_adc_peak_dbfs':db(np.max(np.abs(raw))),
         'raw_if_band_rms_dbfs':{f'{lo}-{hi}Hz':db(band_rms(f,powr,lo,hi)) for lo,hi in ((11800,12200),(12300,16000),(8000,11700),(165,3400))},
         'raw_if_peak_psd_bins_hz':[],'demodulated_af_rms_dbfs':db(np.sqrt(np.mean(af.astype(np.float64)**2))),
         'demodulated_af_peak_dbfs':db(np.max(np.abs(af))),
         'demodulated_af_speech_band_rms_dbfs':db(band_rms(fa,pa,165,3400)),
         'method':'live receive-only USB capture; 200 ms startup trimmed; software Receiver IF demod, 12 kHz carrier; Welch band powers; no transmit or stored audio waveform'}
    idx=np.argsort(powr)[-12:][::-1];out['raw_if_peak_psd_bins_hz']=[{'hz':round(float(f[i]),2),'psd_dbfs_hz':db(np.sqrt(powr[i]))} for i in idx]
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))


if __name__=='__main__':main()
