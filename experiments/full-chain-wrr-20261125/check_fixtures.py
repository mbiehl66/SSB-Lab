import json, math, hashlib
from pathlib import Path
import soundfile as sf
from scipy import signal as sg
import numpy as np
p=Path(__file__).parent; FS=48000

def bp(x):return sg.sosfilt(sg.butter(4,(300,2900),fs=FS,btype='bandpass',output='sos'),x)
def read(f):
 x,s=sf.read(f,dtype='float32');g=math.gcd(FS,s);return sg.resample_poly(x,FS//g,s//g)
def rms(x):return np.sqrt(np.mean(x*x,dtype=np.float64))
def demod(x):
 h=sg.firwin(255,(8000,11700),fs=FS,pass_zero=False,scale=False,window='hamming')
 sos=np.vstack((sg.butter(6,3400,fs=FS,output='sos'),sg.butter(4,165,fs=FS,btype='highpass',output='sos')))
 return sg.sosfilt(sos,2*sg.lfilter(h,[1],x)*np.cos(2*np.pi*12000*np.arange(1,len(x)+1)/FS))
rows=[]
for idx,i in enumerate(json.loads((p/'speech.json').read_text())):
 c=bp(read(p/(i['id']+'.flac')));c*=.05/rms(c);start=10*FS;stop=start+len(c);total=math.ceil((stop+2*FS)/512)*512
 carrier=np.exp(2j*np.pi*12000*np.arange(total)/FS)
 s=np.zeros(total);s[start:stop]=c
 ifs=np.real(np.conj(sg.hilbert(s))*carrier)
 ds=demod(ifs)
 for label in ('gaussian','furnace','solar'):
  n=bp(np.random.default_rng(1923+idx).normal(size=total)) if label=='gaussian' else bp(read(p/(label+'.flac')))[:total]
  assert len(n)==total
  n=n*.05/rms(n[start:stop]);ifn=np.real(np.conj(sg.hilbert(n))*carrier);dn=demod(ifn)
  dsr=20*np.log10(rms(ds[start:stop])/rms(dn[start:stop]));maxes=[]
  for snr in (-10,-5,0,5,10): maxes.append(float(np.max(abs(ifs+ifn*10**(-snr/20)))))
  rows.append(dict(speaker=i['speaker'],noise=label,speech_seconds=len(c)/FS,noise_warmup_rms_ratio_db=float(20*np.log10(rms(n[:start])/rms(n[start:stop]))),demod_snr_offset_db=float(dsr),max_if_peak=max(maxes)))
(p/'fixture_checks.json').write_text(json.dumps(rows,indent=2)+'\n')
print('Reference words/utterances:',sum(len(i['text'].split()) for i in json.loads((p/'speech.json').read_text())),len(rows)//3)
print('demod SNR offset range:',min(r['demod_snr_offset_db'] for r in rows),max(r['demod_snr_offset_db'] for r in rows))
print('largest pre-limiter IF peak:',max(r['max_if_peak'] for r in rows))
for n in ('gaussian','furnace','solar'):
 print(n,[(round(r['noise_warmup_rms_ratio_db'],2),round(r['demod_snr_offset_db'],2)) for r in rows if r['noise']==n])
