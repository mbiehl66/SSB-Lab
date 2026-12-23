import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
import numpy as np, scipy.signal as s, scipy.fft as fft, pandas as pd, time, pathlib, subprocess, hashlib, json
from numba import njit
FS=48000
ROOT=pathlib.Path(__file__).resolve().parent
@njit
def notch_run(x, freqs, widths, depths, hop, fs):
 # archived RxFrontEnd setNotches matching, fading and persistent DF-II states;
 # fixed chosen order by score; 60-slot cap including retiring slots.
 F=np.zeros(60); W=np.zeros(60); D=np.zeros(60); M=np.zeros(60); Z1=np.zeros(60); Z2=np.zeros(60); n=0; out=np.zeros_like(x); alpha=1-np.exp(-1/(fs*.03))
 for j in range(len(freqs)):
  f2=np.zeros(60);w2=np.zeros(60);d2=np.zeros(60);m2=np.zeros(60);z12=np.zeros(60);z22=np.zeros(60);claimed=np.zeros(60,np.bool_);n2=0
  for k in range(freqs.shape[1]):
   f=freqs[j,k];w=widths[j,k];d=depths[j,k]
   if f<=0:break
   match=-1
   for l in range(n):
    if not claimed[l] and abs(F[l]-f)<max(16,min(W[l],w)*.25):match=l;break
   f2[n2]=f;w2[n2]=w;d2[n2]=d
   if match>=0:
    claimed[match]=True;m2[n2]=M[match];z12[n2]=Z1[match];z22[n2]=Z2[match]
   n2+=1
  for l in range(n):
   if not claimed[l] and M[l]>.002 and n2<60:
    f2[n2]=F[l];w2[n2]=W[l];m2[n2]=M[l];z12[n2]=Z1[l];z22[n2]=Z2[l];n2+=1
  F=f2;W=w2;D=d2;M=m2;Z1=z12;Z2=z22;n=n2
  b0=np.zeros(n);b1=np.zeros(n);a2=np.zeros(n)
  for k in range(n):
   ww=2*np.pi*F[k]/fs;a=np.sin(ww)*W[k]/(2*F[k]);b0[k]=1/(1+a);b1[k]=-2*np.cos(ww)/(1+a);a2[k]=(1-a)/(1+a)
  for t in range(j*hop,min((j+1)*hop,len(x))):
   y=x[t]
   for k in range(n):
    M[k]+=alpha*(D[k]-M[k]);ny=b0[k]*y+Z1[k];Z1[k]=b1[k]*y-b1[k]*ny+Z2[k];Z2[k]=b0[k]*y-a2[k]*ny;y+=(ny-y)*.95*M[k]
   out[t]=y
 return out

@njit
def detect(db,hz):
 freq=np.zeros((len(db),48));width=np.zeros_like(freq);depth=np.zeros_like(freq)
 for j in range(len(db)):
  row=db[j]; candidates=np.zeros((len(row),3));nc=0
  for k in range(max(3,int(np.ceil(800/hz))),min(len(row)-3,int(2950/hz))+1):
   v=row[k]
   if v<-110 or v<=row[k-1] or v<row[k+1]:continue
   vals=np.empty(17)
   for l in range(17):vals[l]=row[k+l-8]
   floor=np.median(vals);dep=v-floor
   if dep<4:continue
   half=floor+dep*.5;a=k;b=k;maxb=max(2,round(60/hz))
   while a>1 and a>=k-maxb and row[a-1]>=half:a-=1
   while b<len(row)-2 and b<=k+maxb and row[b+1]>=half:b+=1
   w=max(hz,(b-a+1)*hz)
   if w>60:continue
   den=row[k-1]-2*v+row[k+1];frac=max(-.5,min(.5,.5*(row[k-1]-row[k+1])/den)) if abs(den)>1e-6 else 0
   candidates[nc,0]=(k+frac)*hz;candidates[nc,1]=w;candidates[nc,2]=dep;nc+=1
  order=np.argsort(-candidates[:nc,2]);n=0;chosen=np.zeros(48)
  for k in order:
   f,w,dep=candidates[k];ok=True
   for l in range(n):
    if abs(freq[j,l]-f)<=max(18,chosen[l]*.5,w*.5):ok=False;break
   if ok:
    freq[j,n]=round(f*100)/100;chosen[n]=w;width[j,n]=max(8,min(80,w*2+4));depth[j,n]=max(.35,min(1,dep/8));n+=1
    if n==48:break
 return freq,width,depth
FIR=s.firwin(97,4500,fs=FS)
def rms(x):return np.sqrt(np.mean(x*x)+1e-20)
def settings(x,factor=1,ms=8):
 h=48*ms;n=4096//factor;hd=h//factor
 z=x if factor==1 else s.upfirdn(FIR,x,down=4)[:(len(x)+3)//4]
 fr=np.lib.stride_tricks.sliding_window_view(np.pad(z,(n,0)),n)[::hd][:int(np.ceil(len(x)/h))]
 mag=abs(fft.rfft(fr*np.blackman(n),axis=1))/n;a=.2**(ms/8)
 return detect(20*np.log10(s.lfilter([1-a],[1,-a],mag,axis=0)+1e-12),FS/4096)
@njit
def match(a,b):
 n=np.count_nonzero(a);m=np.count_nonzero(b);used=np.zeros(m,np.bool_);iout=[];jout=[];diff=[]
 # closest unmatched pair, repeated, tolerance 18 Hz.
 taken=np.zeros(n,np.bool_)
 for k in range(min(n,m)):
  best=18.000001;ii=-1;jj=-1
  for i in range(n):
   if taken[i]:continue
   for j in range(m):
    if used[j]:continue
    d=abs(a[i]-b[j]);
    if d<best:best=d;ii=i;jj=j
  if ii<0:break
  taken[ii]=True;used[jj]=True;iout.append(ii);jout.append(jj);diff.append(best)
 return iout,jout,diff

def compare(ref,alt,lag=0,ms=8):
 F,W,D=ref;f,w,d=alt;tp=0;total=0;other=0;df=[];dw=[];dd=[]
 for i in range(125,len(F)-lag):
  j=(i+lag)//(ms//8);a=F[i];b=f[j];ii,jj,delta=match(a,b);tp+=len(ii);total+=np.count_nonzero(a);other+=np.count_nonzero(b)
  df.extend(delta);dw.extend(abs(W[i,ii]-w[j,jj]));dd.extend(abs(D[i,ii]-d[j,jj]))
 return dict(reference_teeth=total,matched=tp,recall_pct=100*tp/total,precision_pct=100*tp/other,median_freq_change_hz=np.median(df),p90_freq_change_hz=np.quantile(df,.9),width_unchanged_pct=100*np.mean(np.array(dw)<1e-6),median_width_change_hz=np.median(dw),p90_width_change_hz=np.quantile(dw,.9),median_depth_change=np.median(dd),p90_depth_change=np.quantile(dd,.9))

def noise():
 p=ROOT.parent/'Furnace Noise 1.mp4';x=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(p),'-f','f32le','-ac','1','-ar',str(FS),'-']),dtype='<f4').astype(float)[4800:-4800]
 return s.sosfiltfilt(s.butter(6,[250,2950],fs=FS,btype='bandpass',output='sos'),x)
def main():
 x=noise();ref=settings(x);F,W,D=ref;a=F[125:];w=W[125:];d=D[125:];valid=a>0;grid=np.arange(800,2951,FS/4096)
 coverage=np.any((abs(a[:,:,None]-grid[None,None,:])<=18)&valid[:,:,None],axis=1);half=len(a)//2;occ=pd.DataFrame(dict(freq_hz=grid,occupancy=coverage.mean(0),first_half=coverage[:half].mean(0),second_half=coverage[half:].mean(0)));occ.to_csv(ROOT/'occupancy.csv',index=False)
 props=dict(source_sha256=hashlib.sha256((ROOT.parent/'Furnace Noise 1.mp4').read_bytes()).hexdigest(),duration_s=len(x)/FS,frames=len(a),mean_teeth=valid.sum(1).mean(),median_teeth=np.median(valid.sum(1)),p10_teeth=np.quantile(valid.sum(1),.1),p90_teeth=np.quantile(valid.sum(1),.9),median_width_hz=np.median(w[valid]),width_at_80_pct=100*np.mean(w[valid]==80),median_depth=np.median(d[valid]),depth_at_one_pct=100*np.mean(d[valid]==1),half_occupancy_corr=np.corrcoef(occ.first_half,occ.second_half)[0,1],max_fixed_occupancy=occ.occupancy.max(),median_fixed_occupancy=occ.occupancy.median());(ROOT/'properties.json').write_text(json.dumps(props,indent=2));print(props,flush=True)
 rows=[dict(lag_ms=k*8,**compare(ref,ref,lag=k)) for k in [1,2,3,4,8,16,32,64,125,250]];pd.DataFrame(rows).to_csv(ROOT/'persistence.csv',index=False);print(pd.DataFrame(rows).to_string(index=False),flush=True)
 out=[]
 for fac,ms in [(1,8),(1,16),(1,32),(1,64),(4,8),(4,16),(4,32),(4,64)]:
  q=settings(x,fac,ms);y=notch_run(x,*q,48*ms,FS);det=[];cas=[]
  for k in range(3):
   t=time.perf_counter();qq=settings(x,fac,ms);t1=time.perf_counter();yy=notch_run(x,*qq,48*ms,FS);t2=time.perf_counter();det.append(t1-t);cas.append(t2-t1)
  r=dict(factor=fac,hop_ms=ms,fft_size=4096//fac,fft_per_s=1000/ms,detector_ms_per_audio_s=1000*np.median(det)/(len(x)/FS),cascade_ms_per_audio_s=1000*np.median(cas)/(len(x)/FS),total_ms_per_audio_s=1000*np.median(np.array(det)+cas)/(len(x)/FS),noise_att_db=20*np.log10(rms(x[FS:])/rms(y[FS:])),mean_teeth=np.count_nonzero(q[0])/len(q[0]),**compare(ref,q,ms=ms));out.append(r);pd.DataFrame(out).to_csv(ROOT/'noise_timing.csv',index=False);print(r,flush=True)
if __name__=='__main__':main()
