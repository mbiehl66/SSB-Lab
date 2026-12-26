import csv, io, zipfile
from pathlib import Path
import numpy as np
from scipy import signal, ndimage
import soundfile as sf
FS=8000; GRID=np.arange(0,60,.5); K=np.arange(-1,51)

def detect(x,nfft):
    # Local power prominence, normalized for FFT grid; two fixed families.
    f=np.fft.rfftfreq(nfft,1/FS); df=f[1]
    p=np.abs(np.fft.rfft(x*signal.windows.blackman(nfft),nfft))**2
    floor=ndimage.median_filter(p,size=2*int(22/df)+1,mode='nearest')
    db=10*np.log10((p+1e-20)/(floor+1e-20))
    teeth=(GRID[:,None,None]+np.array([0,24])[None,:,None]+60*K[None,None,:]).reshape(len(GRID),-1)
    valid=(teeth>=300)&(teeth<=2700)
    d=np.interp(teeth,f,db); d=np.where(valid,d,0)
    n=valid.sum(1); score=(np.clip(d,0,15)*valid).sum(1)/n
    j=np.argmax(score); t=teeth[j]; d=d[j]; v=valid[j]
    support=((d>=7)&v).sum()/n[j]
    bands=sum(np.any((d>=7)&v&(t>=lo)&(t<lo+480)) for lo in range(300,2700,480))
    family_support=[((d[a:a+len(K)]>=7)&v[a:a+len(K)]).sum()/v[a:a+len(K)].sum() for a in (0,len(K))]
    passed=score[j]>=4.5 and support>=.35 and bands>=4 and min(family_support)>=.35
    ii=np.flatnonzero(v&(d>=7)); order=ii[np.argsort(-d[ii])[:60]]
    return float(GRID[j]),bool(passed),float(score[j]),t[order],float(support)

def bank(x,teeth,width=8):
    sos=np.array([np.r_[*signal.iirnotch(f,f/width,FS)] for f in teeth]).reshape(-1,6)
    return signal.sosfilt(sos,x) if len(sos) else x.copy()

def rms(x):return np.sqrt(np.mean(x*x))
def attenuation(x,y):return 20*np.log10(rms(x)/max(rms(y),1e-20))
def err(x,y):return abs((x-y+30)%60-30)

def main():
    rng=np.random.default_rng(121221); t=np.arange(FS*12)/FS
    sos=signal.butter(4,[250,2950],btype='bandpass',fs=FS,output='sos')
    z=zipfile.ZipFile('/mnt/data/SSB_LibriSpeech_FLAC_part_04.zip'); names=[n for n in z.namelist() if '/dev/' in n and n.endswith('.flac')][:4]
    speech=[]
    for n in names:
        x,fs=sf.read(io.BytesIO(z.read(n))); x=signal.resample_poly(x,FS//np.gcd(fs,FS),fs//np.gcd(fs,FS))
        x=signal.sosfilt(sos,x[:len(t)]); speech.append(x/rms(x))
    rows=[]
    for seed in range(8):
        phase=rng.uniform(0,60); freq=np.array([phase+o+60*k for o in [0,24] for k in K]); freq=freq[(freq>=300)&(freq<=2700)]
        amps=np.exp(rng.normal(0,.75,len(freq))); amps[rng.choice(len(freq),15,replace=False)]*=.05
        noise=np.sum(amps[:,None]*np.cos(2*np.pi*freq[:,None]*t+rng.uniform(0,2*np.pi,len(freq))[:,None]),axis=0)
        noise*=1+.35*np.cos(2*np.pi*60*t+.2); noise/=rms(noise)
        bg=signal.sosfilt(sos,rng.normal(size=len(t))); bg/=rms(bg); noise+=.35*bg; noise/=rms(noise)
        s=speech[seed%len(speech)]
        for snr in [-10,-5,0,5,10]:
            x=noise+s*10**(snr/20)
            for nfft in [2048,4096,8192]:
                hop=800; consecutive=[]; lock=None
                for end in range(nfft,len(x)+1,hop):
                    off,ok,score,teeth,support=detect(x[end-nfft:end],nfft)
                    if ok:
                        if consecutive and err(off,consecutive[-1])>1:consecutive=[]
                        consecutive.append(off)
                    else:consecutive=[]
                    if len(consecutive)>=3:
                        lock=(end/FS,off,teeth);break
                if lock:
                    sec,off,teeth=lock; y=bank(noise,teeth); ys=bank(s,teeth)
                    rows.append([seed,snr,nfft,1,sec,err(off,phase),len(teeth),attenuation(noise[FS:],y[FS:]),attenuation(s[FS:],ys[FS:])])
                else:rows.append([seed,snr,nfft,0,'','','','',''])
    with open('synthetic.csv','w') as f:
        w=csv.writer(f);w.writerow(['seed','snr','fft','lock','seconds','offset_error_hz','teeth','noise_atten_db','speech_atten_db']);w.writerows(rows)
    controls=[]
    for s in speech:
        for name,x in [('speech',s),('white',rng.normal(size=len(t))),('speech_white',s+rng.normal(size=len(t)))]:
            for nfft in [2048,4096,8192]:
                streak=0; last=None; locked=False
                for end in range(nfft,len(x)+1,800):
                    off,ok,*_=detect(x[end-nfft:end],nfft)
                    streak=(streak+1 if last is not None and err(off,last)<=1 else 1) if ok else 0;last=off
                    if streak>=3:locked=True;break
                controls.append([name,nfft,int(locked)])
    with open('controls.csv','w') as f:
        w=csv.writer(f);w.writerow(['input','fft','false_lock']);w.writerows(controls)
    for nfft in [2048,4096,8192]:
        for snr in [-10,-5,0,5,10]:
            a=[r for r in rows if r[1]==snr and r[2]==nfft]; b=[r for r in a if r[3]]
            print(nfft,snr,len(b),len(a),*[round(float(np.median([r[i] for r in b])),3) if b else None for i in [4,5,6,7,8]])
        print('false locks',sum(r[2] for r in controls if r[1]==nfft),'/12')
if __name__=='__main__':main()
