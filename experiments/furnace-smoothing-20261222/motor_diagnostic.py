import numpy as np, scipy.signal as s, pandas as pd
from characterize import ROOT,FS,load,sources
# Modulation spectrum in independent non-overlapping 4 s intervals, in three RF audio subbands.
# Source1 frequencies selected by prior study; source2 weak 14.65 Hz candidate.
rows=[]
for rec,name in enumerate(sources,1):
 x=load(name)[4800:-4800]
 for band in [(800,1400),(1400,2100),(2100,2950)]:
  z=s.sosfiltfilt(s.butter(6,band,fs=FS,btype='bandpass',output='sos'),x)
  e=s.resample_poly(abs(s.hilbert(z)),1,48)
  for block in range(len(e)//4000):
   a=e[block*4000:(block+1)*4000];f,p=s.periodogram(a,fs=1000,window='hann',detrend='constant');db=10*np.log10(p+1e-25)
   for nominal in ([17.33,137.45,274.90] if rec==1 else [14.65]):
    k=np.where(abs(f-nominal)<=1.5)[0];i=k[np.argmax(p[k])];bg=(abs(f-nominal)>=3)&(abs(f-nominal)<=12);prom=db[i]-np.median(db[bg]);rows.append(dict(recording=rec,band_low=band[0],band_high=band[1],block=block,nominal_hz=nominal,peak_hz=f[i],prominence_db=prom))
d=pd.DataFrame(rows);d.to_csv(ROOT/'motor_diagnostic.csv',index=False)
print(d.groupby(['recording','nominal_hz']).agg(block_bands=('prominence_db','size'),median_prominence=('prominence_db','median'),min_prominence=('prominence_db','min'),n_over_6=('prominence_db',lambda x:(x>=6).sum()),min_hz=('peak_hz','min'),max_hz=('peak_hz','max')).to_string())
