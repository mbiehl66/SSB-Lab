import os
os.environ['OMP_NUM_THREADS']='1';os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np, scipy.signal as s, scipy.fft as fft, soundfile as sf, zipfile, io, csv, hashlib, re, subprocess, time, pathlib
from numba import njit
from concurrent.futures import ProcessPoolExecutor
from faster_whisper import WhisperModel
ROOT=pathlib.Path(__file__).parent; FS=8000; ANCH=[-10,-5,0,5,10]; WTS=[.1,.325,.325,.2,.05]
ARMS=[('off',0,0,0),('ref4096',48000,4096,8),('r512_8',8000,512,8),('r1024_8',8000,1024,8),('r1024_16',8000,1024,16)]
def rms(x):return np.sqrt(np.mean(x*x)+1e-20)
def sha(x):return hashlib.sha256(np.asarray(x,dtype='<f4').tobytes()).hexdigest()
def bp(x,fs):return s.sosfiltfilt(s.butter(6,[250,2950],fs=fs,btype='bandpass',output='sos'),x)
@njit(cache=True)
def detect(db,hz):
 F=np.zeros((len(db),48)); W=np.zeros_like(F); D=np.zeros_like(F)
 for j in range(len(db)):
  row=db[j]; candidates=np.zeros((len(row),3)); nc=0
  for k in range(max(9,int(np.ceil(800/hz))),min(len(row)-9,int(2950/hz))+1):
   v=row[k]
   if v<-110 or v<=row[k-1] or v<row[k+1]:continue
   floor=np.median(row[k-8:k+9]);dep=v-floor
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
    if abs(F[j,l]-f)<=max(18,chosen[l]*.5,w*.5):ok=False;break
   if ok:
    F[j,n]=round(f*100)/100;chosen[n]=w;W[j,n]=max(8,min(80,w*2+4));D[j,n]=max(.35,min(1,dep/8));n+=1
    if n==48:break
 return F,W,D
@njit(cache=True)
def run(x, freqs,widths,depths,hop,fs):
 F=np.zeros(60);W=np.zeros(60);D=np.zeros(60);M=np.zeros(60);Z1=np.zeros(60);Z2=np.zeros(60);n=0;out=np.zeros_like(x);alpha=1-np.exp(-1/(fs*.03))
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

def settings(x,fs,n,ms):
 h=fs*ms//1000;z=np.pad(x,(n,0));fr=np.lib.stride_tricks.sliding_window_view(z,n)[::h][:int(np.ceil(len(x)/h))];mag=abs(fft.rfft(fr*np.blackman(n),axis=1))/n;a=.2**(ms/8);mag=s.lfilter([1-a],[1,-a],mag,axis=0);return detect(20*np.log10(mag+1e-12),fs/n)
def count(ref,hyp):
 a=re.findall(r"[a-z0-9']+",ref.lower());b=re.findall(r"[a-z0-9']+",hyp.lower());prev=[(0,0,j) for j in range(len(b)+1)]
 for i,aa in enumerate(a,1):
  row=[(0,i,0)]
  for j,bb in enumerate(b,1):
   q=prev[j-1];sub=(q[0]+(aa!=bb),q[1],q[2]);q=prev[j];dele=(q[0],q[1]+1,q[2]);q=row[j-1];ins=(q[0],q[1],q[2]+1);row.append(min([sub,dele,ins],key=sum))
  prev=row
 S,D,I=prev[-1];return len(a),len(a)-S-D,S,D,I

