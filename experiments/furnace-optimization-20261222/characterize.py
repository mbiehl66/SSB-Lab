import numpy as np, scipy.signal as s, scipy.ndimage as nd, subprocess, pathlib, json, hashlib
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from scipy.fft import rfft
ROOT=pathlib.Path(__file__).resolve().parent
FS=48000
sources=['Furnace Noise 1.mp4','Furnace noise 2a.mp4']
def load(name):
 p=ROOT.parent/name
 x=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(p),'-f','f32le','-ac','1','-ar',str(FS),'-']),dtype='<f4').astype(float)
 return x

def residual(x,n=4096,hop=4096):
 frames=np.lib.stride_tricks.sliding_window_view(x,n)[::hop]
 P=abs(rfft(frames*np.blackman(n)))**2
 db=10*np.log10(P+1e-14); floor=nd.median_filter(db,size=(1,17)); return db,db-floor,np.arange(P.shape[1])*FS/n

def examine(x,seed=42):
 # Nonoverlapping windows avoid inflated serial correlation.
 d,r,f=residual(x); band=(f>=800)&(f<=2950); R=r[:,band]; R=R-R.mean(1,keepdims=True); R/=np.linalg.norm(R,axis=1,keepdims=True)+1e-12
 # shift correlations across +/- 94 Hz: demean residuals locally within aligned region
 def best(a,b):
  vals=[]
  for k in range(-8,9):
   A=a[:,max(k,0):a.shape[1]+min(k,0)]; B=b[:,max(-k,0):b.shape[1]-max(k,0)]; A=A-A.mean(1,keepdims=True); B=B-B.mean(1,keepdims=True)
   vals.append(np.sum(A*B,axis=1)/(np.linalg.norm(A,axis=1)*np.linalg.norm(B,axis=1)+1e-12))
  vals=np.array(vals).T; return vals[:,8],vals.max(1),vals.argmax(1)-8
 rng=np.random.default_rng(seed); a=R[:-1]; b=R[1:]; c=R[rng.permutation(len(R))[:len(a)]]; v0,v1,lag=best(a,b); q0,q1,_=best(a,c)
 # phase randomization preserves long-run PSD but destroys organized time dependence
 z=rfft(x); random_phase=rng.uniform(0,2*np.pi,len(z)); random_phase[0]=np.angle(z[0]); random_phase[-1]=np.angle(z[-1]); sur=np.fft.irfft(abs(z)*np.exp(1j*random_phase),n=len(x)); _,rr,_=residual(sur); S=rr[:,band]; s0,s1,_=best(S[:-1],S[1:]);
 # normalized envelope periodicity, PSD of 800-2950 filtered audio, low-frequency modulation
 xf=s.sosfiltfilt(s.butter(6,[800,2950],fs=FS,btype='bandpass',output='sos'),x)
 env=abs(s.hilbert(xf)); env=s.resample_poly(env,1,48); ef,ep=s.welch(env-env.mean(),fs=1000,nperseg=min(len(env),4096)); peaks=s.find_peaks(ep,prominence=0)[0]; pp=peaks[(ef[peaks]>=5)&(ef[peaks]<=300)]; top=pp[np.argsort(ep[pp])[-5:][::-1]]; med=nd.median_filter(10*np.log10(ep+1e-20),size=41)
 # average frequency profile, peak excess at candidate spacings after removing local baseline
 dd,rr,ff=residual(x,n=16384,hop=8192); M=np.median(rr,axis=0); sel=(ff>=800)&(ff<=2950); M=M[sel]; M-=M.mean(); ac=s.correlate(M,M,mode='full')[len(M)-1:]; ac/=ac[0]+1e-12; lo=int(20/(FS/16384)); hi=int(300/(FS/16384)); ap=s.find_peaks(ac[lo:hi+1])[0]+lo; at=ap[np.argsort(ac[ap])[-5:][::-1]]
 return dict(duration=len(x)/FS,nonoverlap_frames=len(R),adjacent_zero_corr=float(np.median(v0)),adjacent_best_corr=float(np.median(v1)),shuffled_zero_corr=float(np.median(q0)),shuffled_best_corr=float(np.median(q1)),surrogate_zero_corr=float(np.median(s0)),surrogate_best_corr=float(np.median(s1)),median_abs_shift_hz=float(np.median(abs(lag))*FS/4096),envelope_peaks_hz_db=[(round(float(ef[k]),2),round(float(10*np.log10(ep[k]+1e-20)-med[k]),2)) for k in top],spectral_spacing_corr=[(round(float(k*FS/16384),2),round(float(ac[k]),3)) for k in at]),(d,r,f,ef,ep)

if __name__=='__main__':
 fig,ax=plt.subplots(2,2,figsize=(12,7),layout='constrained'); out={}
 for i,name in enumerate(sources):
  x=load(name); x=x[int(.1*FS):-int(.1*FS)]; rec,(d,r,f,ef,ep)=examine(x); rec['source_sha256']=hashlib.sha256((ROOT.parent/name).read_bytes()).hexdigest();out[name]=rec
  db,res,f=residual(x,4096,384); sel=(f>=250)&(f<=3000); ax[i,0].imshow(res[:,sel].T,aspect='auto',origin='lower',extent=[0,len(x)/FS,f[sel][0],f[sel][-1]],vmin=-5,vmax=12,cmap='magma');ax[i,0].set_title(name+' — local spectral excess');ax[i,0].set_xlabel('Time (s)');ax[i,0].set_ylabel('Frequency (Hz)');ax[i,1].plot(ef,10*np.log10(ep+1e-20));ax[i,1].set_xlim(5,300);ax[i,1].set_title('Envelope modulation PSD');ax[i,1].set_xlabel('Frequency (Hz)');ax[i,1].set_ylabel('dB (relative units)')
 fig.savefig(ROOT/'characterization.png',dpi=140);(ROOT/'characterization.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
