import pathlib,subprocess,json
import numpy as np
from scipy import signal,ndimage
FS=16000
P=pathlib.Path
src=P("project_sources")
target=next(P("noisecheck").rglob("*.wav"))
def read(p):
 b=subprocess.check_output(["ffmpeg","-v","error","-i",str(p),"-f","f32le","-ac","1","-ar",str(FS),"-"])
 return np.frombuffer(b,dtype="<f4").astype(float)
def spec(x):
 f,t,z=signal.stft(x,fs=FS,window="hann",nperseg=8192,noverlap=6144,boundary=None)
 p=abs(z)**2
 db=10*np.log10(p+1e-14)
 white=db-ndimage.median_filter(db,size=(81,1),mode="nearest")
 return f,t,db,white
paths={"upload":target,"solar1":src/"12-Solar-noise-1a.mp4","solar2":src/"15-Solar-noise-2a.mp4",
 "furnace1":src/"13-Furnace-Noise-1.mp4","furnace2":src/"14-Furnace-noise-2a.mp4"}
specs={k:spec(read(p)) for k,p in paths.items()}
f,t,db,w=specs["upload"]
band=(f>=800)&(f<=2950)
def template(a):
 _,_,_,v=a
 return np.median(v[band],axis=1)
templates={k:template(a) for k,a in specs.items()}
def corr(a,b):
 a=a-np.mean(a);b=b-np.mean(b)
 return float(np.dot(a,b)/(np.linalg.norm(a)*np.linalg.norm(b)+1e-20))
def best(a,b):
 return max((corr(a[max(0,k):len(a)+min(0,k)],b[max(0,-k):len(b)-max(0,k)]),k*FS/8192)
  for k in range(-5,6))
def lattice(v):
 ff=f[band];v=np.maximum(v,0)
 scores=[]
 for spacing in np.arange(48,220,.2):
  val=abs(np.sum(v*np.exp(2j*np.pi*ff/spacing)))/(np.sum(v)+1e-20)
  scores.append((val,spacing))
 return max(scores)
for k,(ff,tt,dd,ww) in specs.items():
 a=templates[k];lat,sp=lattice(a)
 peaks,_=signal.find_peaks(a,distance=round(8/(FS/8192)),prominence=3)
 top=sorted(peaks,key=lambda i:a[i],reverse=True)[:12]
 print(k,json.dumps({"seconds":round(len(tt)*2048/FS,2),"lattice":round(lat,3),"spacing":round(sp,1),
  "peaks_hz_db":[[round(f[band][i],1),round(a[i],1)] for i in top],
  "corr_to_upload":{l:[round(best(a,b)[0],3),round(best(a,b)[1],1)] for l,b in templates.items() if l!=k}}))
windows=[]
for start in np.arange(0,t[-1]-3,4):
 ix=(t>=start)&(t<start+4)
 v=np.median(w[band][:,ix],axis=1);lat,sp=lattice(v)
 windows.append(dict(start=round(float(start),1),lattice=round(lat,3),spacing=round(sp,1),
  corr={k:round(best(v,a)[0],3) for k,a in templates.items() if k!="upload"}))
print("windows",json.dumps(windows))
