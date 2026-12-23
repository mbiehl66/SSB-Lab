"""Noise-only acoustic spectrum validation; no ASR/WRR inference.
Usage: python validate.py /path/to/Solar-noise-2a.mp4 [output directory]
Models must be exact tracked 16 kHz files in the working application.
"""
from pathlib import Path
import sys, subprocess, json, hashlib
import numpy as np
from scipy import signal
ROOT=Path(__file__).resolve().parent
APP=ROOT.parents[1]/'app/SSB_Speech_Lab_v4_2_0'
sys.path.insert(0,str(APP))
from ssb.suppression.neural.neural_stream import StreamBackend
FS=48000
src=Path(sys.argv[1]); dst=Path(sys.argv[2] if len(sys.argv)>2 else '.');dst.mkdir(parents=True,exist_ok=True)
a=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(src),'-ac','1','-ar',str(FS),'-f','f32le','-']),dtype='<f4').copy()
a=a[2400:-2400]; x=a.copy()
# Short source repeated with 100 ms crossfade to allow existing tracker's acquisition.
n=4800;fade=np.linspace(0,1,n)
while len(x)<24*FS:
 x=np.concatenate((x[:-n],x[-n:]*(1-fade)+a[:n]*fade,a[n:])).astype('float32')
x=x[:24*FS]; x.tofile(dst/'input.f32')
# Emulate Web Audio Blackman FFT magnitude smoothing.
N=32768;k=np.arange(N);win=.42-.5*np.cos(2*np.pi*k/N)+.08*np.cos(4*np.pi*k/N)
history=np.zeros(N//2);padded=np.pad(x,(N,0));spec=[]
for end in range(4800,len(x)+1,4800):
 mag=np.abs(np.fft.rfft(padded[end:end+N]*win)[:N//2])/N
 history=.55*history+.45*mag
 spec.append((20*np.log10(np.maximum(history,1e-20))).astype('float32'))
np.array(spec).tofile(dst/'spectra.f32')
r=subprocess.check_output(['node',str(ROOT/'solar_front.cjs'),str(dst/'input.f32'),str(dst/'spectra.f32'),str(dst/'solar.f32')],text=True)
tracker=json.loads(r); outputs={'input':x,'solar_only':np.fromfile(dst/'solar.f32',dtype='float32')}
hashes={}
for model in ['dpdfnet2','dpdfnet8']:
 backend=StreamBackend('dpdfnet',packet_ms=40,dpdf_model=model)
 p=backend.packet_size; y=np.concatenate([backend.process(x[i:i+p]) for i in range(0,len(x),p)])
 # Fixed 2174-sample alignment from previous benchmark; 95% wet, mild artifact filtering.
 # This is not a browser transport timing test.
 lag=2174
 alpha=1-np.exp(-2*np.pi*2750/FS)
 soft=signal.lfilter([alpha],[1,alpha-1],signal.lfilter([alpha],[1,alpha-1],y))
 y=.95*(.65*y+.35*soft)+.05*np.pad(x,(lag,0))[:len(x)]
 outputs[model]=y[lag:]
 fname={'dpdfnet2':'dpdfnet2_highrange_step25.onnx','dpdfnet8':'dpdfnet8_ssb_step1000.onnx'}[model]
 b=(APP/'ssb/suppression/neural/models'/fname).read_bytes()
 hashes[model]=hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
# Measure stable interval with high-resolution Welch PSD. Select prominent peaks on input only;
# report matching frequencies, and prominence relative to +/- 12-24 Hz neighbors.
start,end=8*FS,22*FS
ps={}
for key,y in outputs.items():
 f,p=signal.welch(y[start:end],fs=FS,nperseg=16384,noverlap=8192)
 ps[key]=10*np.log10(np.maximum(p,1e-25))
p=ps['input']; peaks,_=signal.find_peaks(p,distance=6)
peaks=[k for k in peaks if 250<=f[k]<=2950 and p[k]-np.median(np.r_[p[k-8:k-4],p[k+5:k+9]])>=8]
peaks=sorted(peaks,key=lambda k:p[k],reverse=True)[:12];peaks.sort()
assert peaks,'No input teeth'
rows=[]
for name,y in outputs.items():
 d=ps[name]; prom=[float(np.max(d[k-1:k+2])-np.median(np.r_[d[k-8:k-4],d[k+5:k+9]])) for k in peaks]
 delta=[float(np.max(p[k-1:k+2])-np.max(d[k-1:k+2])) for k in peaks]
 i=(f>=250)&(f<=2950)
 rows.append(dict(mode=name,band_attenuation_db=round(float(10*np.log10(np.sum(10**(p[i]/10))/np.sum(10**(d[i]/10)))),2),median_tooth_attenuation_db=round(float(np.median(delta)),2),median_tooth_prominence_db=round(float(np.median(prom)),2),teeth_prominent_ge_6db=int(sum(v>=6 for v in prom))))
data=dict(source=src.name,source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),tracker=tracker,model_blob_sha=hashes,frequencies_hz=[round(float(f[k]),2) for k in peaks],results=rows)
(dst/'results.json').write_text(json.dumps(data,indent=2)+'\n');print(json.dumps(data,indent=2))
