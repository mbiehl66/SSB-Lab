import pathlib,glob
import numpy as np,soundfile as sf
from scipy import signal,ndimage
P=pathlib.Path(__file__).resolve().parent.parent.parent
x,fs=sf.read(next((P/'live7300').glob('*.wav')))
x=signal.resample_poly(x,8000,fs)
f,p=signal.welch(x,fs=8000,nperseg=8192,noverlap=4096,window='blackman')
db=10*np.log10(p+1e-20);floor=ndimage.median_filter(db,size=91)
peaks,props=signal.find_peaks(db-floor,height=5,distance=12)
peaks=[i for i in peaks if 300<=f[i]<=2700]
print('global peaks',len(peaks))
for i in sorted(peaks,key=lambda i:db[i]-floor[i],reverse=True)[:45]:
 print(round(f[i],2),round(f[i]%60,2),round(db[i]-floor[i],1),end=' | ')
print()
grid=np.arange(0,60,.5);ks=np.arange(-1,51)
tones=grid[:,None]+60*ks
valid=(tones>=300)&(tones<=2700)
rows=[]
for end in range(4096,len(x)+1,800):
 z=x[end-4096:end];f=np.fft.rfftfreq(4096,1/8000)
 p=abs(np.fft.rfft(z*signal.windows.blackman(4096)))**2
 fl=ndimage.median_filter(p,size=21,mode='nearest')
 db=10*np.log10((p+1e-20)/(fl+1e-20))
 d=np.interp(tones,f,db);d=np.where(valid,d,0)
 sc=(np.clip(d,0,15)*valid).sum(1)/valid.sum(1)
 sup=((d>=7)&valid).sum(1)/valid.sum(1)
 j=np.argmax(sc);rows.append((end/8000,grid[j],sc[j],sup[j]))
print('2s best single-family summary')
for sec in range(0,63,2):
 a=np.array([r for r in rows if sec<=r[0]<sec+2])
 if len(a):
  hist=np.bincount(np.round(a[:,1]*2).astype(int),minlength=120)
  j=hist.argmax()
  print(sec,'offset',j/2,'count',hist[j],'/20','score',round(float(np.median(a[:,2])),1),'support',round(float(np.median(a[:,3])),2))
