"""Compare identical causal input features using the trained normalized v12 PyTorch and ONNX graphs."""
import json, hashlib, subprocess, tempfile, time, zipfile
from pathlib import Path
from collections import deque
import numpy as np
import torch
from scipy.signal import resample_poly
from convert_vad import load, session, validate
p=Path(__file__).resolve().parent
net=load(p/'vad_v12_norm.pt'); s=session(p/'vad_v12_norm.onnx');torch.set_num_threads(1)
report=validate(net,p/'vad_v12_norm.onnx'); rows=[];all_err=[];t_pt=[];t_ort=[]
with zipfile.ZipFile('/mnt/data/SSB Recordings.zip') as z, tempfile.TemporaryDirectory() as d, torch.inference_mode():
    for k,name in enumerate(n for n in z.namelist() if n.endswith('.mp3') and not n.startswith('__MACOSX/')):
        mp3=Path(d)/f'{k}.mp3';mp3.write_bytes(z.read(name))
        x=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(mp3),'-t','20','-ar','48000','-ac','1','-f','f32le','-']),dtype='<f4')
        hist=deque(maxlen=128);window=np.hanning(256).astype(np.float32);buffer=np.zeros(0,dtype=np.float32); power=None; hann_power=float(np.mean(window**2)); alpha=1.-np.exp(-.02/.4)
        expected=[];actual=[]
        for idx in range(0,len(x)-4799,4800):
            buffer=np.concatenate((buffer,resample_poly(x[idx:idx+4800],1,6).astype(np.float32)))
            while len(buffer)>=256:
                mag=np.abs(np.fft.rfft(buffer[:256]*window))/256; frame_power=float((2*np.sum(mag**2)-mag[0]**2-mag[-1]**2)/hann_power); power=frame_power if power is None else power+alpha*(frame_power-power); gain=np.clip(10**(-26/20)/np.sqrt(max(power,1e-12)),10**(-12/20),10**(12/20)); hist.append(np.log1p(35*mag*gain).astype(np.float32));buffer=buffer[160:]
                features=np.stack(tuple(hist),axis=1)[None,:,:]
                t=time.perf_counter_ns();v=net(torch.from_numpy(features)).item();t_pt.append((time.perf_counter_ns()-t)/1e6)
                t=time.perf_counter_ns();q=float(s.run(['probability'],{'features':features})[0][0]);t_ort.append((time.perf_counter_ns()-t)/1e6)
                expected.append(v);actual.append(q)
        a,b=np.array(expected),np.array(actual);e=np.abs(a-b);all_err.extend(e.tolist())
        np.testing.assert_allclose(a,b,atol=2e-5,rtol=2e-5)
        rows.append(dict(recording=name,frames=len(a),max_error=float(e.max()),mean_error=float(e.mean()),disagreements_05=int(np.sum((a>=.5)!=(b>=.5))),disagreements_083=int(np.sum((a>=.83)!=(b>=.83)))))
        print(rows[-1],flush=True)
report.update(recordings=rows,total_frames=len(all_err),max_radio_error=max(all_err),mean_radio_error=float(np.mean(all_err)),timing_ms={n:{'median':float(np.median(t)),'p95':float(np.percentile(t,95)),'max':max(t)} for n,t in [('torch',t_pt),('onnx',t_ort)]},checkpoint_sha256=hashlib.sha256((p/'vad_v12_norm.pt').read_bytes()).hexdigest(),onnx_sha256=hashlib.sha256((p/'vad_v12_norm.onnx').read_bytes()).hexdigest(),note='Linux CPU, sequential inference, 1 thread each, first 20 seconds per recording. No ONNX Python checker; ORT loaded and executed graph. Timing excludes feature extraction.')
(p/'validation_v12.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
