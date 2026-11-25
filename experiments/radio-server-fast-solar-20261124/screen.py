"""Offline acquisition screen on existing solar tracker and exact front worklet."""
import argparse,json,subprocess,pathlib,hashlib
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly,butter,sosfilt,hilbert
P=pathlib.Path
PROFILES=[dict(name='baseline',fft=32768,hop=4800,hits=18,quietHistory=8,quietHits=4,energy=.08,noQuiet=False),dict(name='fast100',fft=32768,hop=4800,hits=8,quietHistory=5,quietHits=2,energy=.20,noQuiet=False),dict(name='fast50',fft=32768,hop=2400,hits=10,quietHistory=6,quietHits=3,energy=.20,noQuiet=False),dict(name='fast50short',fft=16384,hop=2400,hits=10,quietHistory=6,quietHits=3,energy=.20,noQuiet=False),dict(name='fast50strong',fft=16384,hop=2400,hits=10,quietHistory=6,quietHits=3,energy=.35,noQuiet=True)]
PROFILES.append(dict(PROFILES[-1],name='fast50spread',spread=True))
PROFILES.append(dict(PROFILES[-1],name='fast60',only60=True))
def inputs(root):
 for n in ('solar1','solar2'):yield n,np.fromfile(root/(n+'.f32'),'<f4'),'recorded'
 filt=butter(4,[250,2950],btype='bandpass',fs=48000,output='sos');chosen=[];seen=set()
 files=sorted((root/'expanded/LibriSpeech/test-clean').glob('*/*/*.flac'))
 for p in files:
  speaker=p.stem.split('-')[0]
  if speaker in seen or not 4<=sf.info(p).duration<=8:continue
  seen.add(speaker);x,sr=sf.read(p,dtype='float32');x=sosfilt(filt,resample_poly(x,3,1));x=(x*.04/np.sqrt(np.mean(x*x))).astype('<f4');chosen.append((p.stem,x));yield 'speech_'+p.stem,x,'negative'
  if len(chosen)==8:break
 for seed in range(3):
  rng=np.random.default_rng(seed);x=sosfilt(filt,rng.normal(size=480000));x=(x*.04/np.sqrt(np.mean(x*x))).astype('<f4');yield 'gaussian_'+str(seed),x,'negative'
 t=np.arange(480000)/48000;yield 'single_tone',(.03*np.sin(2*np.pi*1000*t)).astype('<f4'),'negative'
 # Challenging voiced-harmonic proxies, not recordings or a speech model.
 for f0 in [100,120,180,220]:
  for drift in [0,3]:
   f=f0*t+drift/(2*np.pi*1.5)*(1-np.cos(2*np.pi*1.5*t));x=np.zeros_like(t)
   for k in range(1,int(2950/f0)):
    hz=k*f0;weight=(np.exp(-.5*((hz-750)/160)**2)+.6*np.exp(-.5*((hz-1200)/220)**2)+.25*np.exp(-.5*((hz-2400)/300)**2))/np.sqrt(k)
    x+=weight*np.sin(2*np.pi*k*f+.7*k)
   x=sosfilt(filt,x);x=(x*.04/np.sqrt(np.mean(x*x))).astype('<f4');yield f'vowel_proxy_{f0}_{drift}',x,'challenge'
 # Unseen speakers: continuous speech and small SSB tuning offsets.
 extra=set(seen)
 for p in files:
  speaker=p.stem.split('-')[0]
  if speaker in extra or not 6<=sf.info(p).duration<=12:continue
  extra.add(speaker);x,sr=sf.read(p,dtype='float32');x=resample_poly(x,3,1);t1=np.arange(len(x))/48000
  for shift in [0,40,-40]:
   a=sosfilt(filt,np.real(hilbert(x)*np.exp(2j*np.pi*shift*t1)) if shift else x);a=(a*.04/np.sqrt(np.mean(a*a))).astype('<f4');yield f'heldout_{p.stem}_{shift}',a,'heldout'
  if len(extra)>=len(seen)+4:break
 # Spectrally broad stationary harmonic controls deliberately violate the
 # presumed formant distribution. These test the limit of spectral inference.
 for f0 in [60,100,120,180]:
  for offset in [0,22]:
   x=sum(np.sin(2*np.pi*(k*f0+offset)*t+.7*k)/np.sqrt(k) for k in range(1,int(2950/f0)))
   x=sosfilt(filt,x);x=(x*.04/np.sqrt(np.mean(x*x))).astype('<f4');yield f'broad_harmonic_{f0}_{offset}',x,'stress'
 for sp in [60,120]:
  for seed in [0,1]:
   rng=np.random.default_rng(seed);freq=np.arange(320,2850,sp);freq=freq[::2] if sp==60 and seed==1 else freq;comb=sum(np.sin(2*np.pi*(f*t+.3*t*t)+rng.uniform(0,2*np.pi)) for f in freq);comb*=1+.45*np.sin(2*np.pi*.7*t);comb=comb*.035/np.sqrt(np.mean(comb*comb));noise=sosfilt(filt,rng.normal(size=len(t)));noise*=.007/np.std(noise);x=(comb+noise).astype('<f4');yield f'comb{sp}_{seed}',x,'positive'
   ident,speech=chosen[seed];speech=np.pad(speech,(96000,len(t)-96000-len(speech)));yield f'comb{sp}_{seed}_speech',(x+speech).astype('<f4'),'mixed'
def spectra(x,c):
 n,h=c['fft'],c['hop'];bins=n//8;c=dict(c,bins=bins);phase=2*np.pi*np.arange(n)/n;win=.42-.5*np.cos(phase)+.08*np.cos(2*phase);z=np.pad(x,(n,0));sm=np.zeros(bins);alpha=.55**(h/4800);out=[]
 for at in range(h,len(x)+1,h):
  m=np.abs(np.fft.rfft(z[at:at+n]*win)[:bins])/n;sm=alpha*sm+(1-alpha)*m;out.append(np.round(20*np.log10(np.maximum(1e-8,sm)),5))
 return np.array(out,dtype='<f4'),c
def reduce(x,y):return float(10*np.log10(max(np.mean(x*x),1e-20)/max(np.mean(y*y),1e-20)))
def main():
 p=argparse.ArgumentParser();p.add_argument('root');p.add_argument('out');p.add_argument('--kind',nargs='+',default=['recorded','negative','positive','mixed']);p.add_argument('--profile',nargs='+',default=None);a=p.parse_args();root=P(a.root).resolve();out=P(a.out);out.mkdir(exist_ok=True,parents=True);rows=[]
 for name,x,kind in inputs(root):
  if kind not in a.kind:continue
  x=x.astype('<f4');pcm=out/'input.f32';x.tofile(pcm)
  for c in PROFILES:
   if a.profile and c['name'] not in a.profile:continue
   spec,config=spectra(x,c);scans=out/'scans.f32';spec.tofile(scans);yfile=out/'output.f32'
   r=json.loads(subprocess.check_output(['node',str(P(__file__).with_name('replay.js')),str(root),str(pcm),str(scans),json.dumps(config),str(yfile)]));y=np.fromfile(yfile,'<f4');assert y.shape==x.shape and np.isfinite(y).all()
   locked=[q for q in r if q['mode']=='locked'];engaged=[q for q in r if q['lines']];hold=[q for q in r if q['mode'] in ('locked','hold')];times=np.array([q['ms'] for q in r]);confirmed=None
   for j in range(len(r)):
    end=j+int(np.ceil(.3*48000/config['hop']))+1
    if end<=len(r) and all(q['mode']=='locked' for q in r[j:end]):confirmed=r[end-1]['t'];break
   row=dict(input=name,kind=kind,profile=config['name'],seconds=len(x)/48000,sha256=hashlib.sha256(x.tobytes()).hexdigest(),first_notch=engaged[0]['t'] if engaged else None,first_lock=locked[0]['t'] if locked else None,confirmed_lock=confirmed,cutoff=confirmed+.5 if confirmed is not None else None,engaged_fraction=len(engaged)/len(r),lock_fraction=len(hold)/len(r),median_lines=float(np.median([q['lines'] for q in r])),attenuation_db=reduce(x,y),tail_attenuation_db=reduce(x[len(x)//2:],y[len(y)//2:]),relative_waveform_error=float(np.linalg.norm(y-x)/max(1e-20,np.linalg.norm(x))),p99_scan_ms=float(np.percentile(times,99)),max_scan_ms=float(max(times)),last_spacing=locked[-1]['spacing'] if locked else None)
   rows.append(row);(out/'measurements.json').write_text(json.dumps(dict(profiles=PROFILES,rows=rows),indent=2)+'\n');(out/(name+'_'+c['name']+'.json')).write_text(json.dumps(r)+'\n');print(name,c['name'],row['first_lock'],round(row['attenuation_db'],2),round(row['engaged_fraction'],2),flush=True)
if __name__=='__main__':main()
