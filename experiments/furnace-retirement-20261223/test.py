import sys,pathlib,time,inspect,hashlib
ROOT=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'furnace_stability'))
from mixed import *
src=inspect.getsource(notch_run.py_func).replace('def notch_run(x, freqs, widths, depths, hop, fs):','def retire_run(x, freqs, widths, depths, hop, fs, cutoff):').replace('for j in range(len(freqs)):', 'work=0; retiring=0; selected=0; total=0\n for j in range(len(freqs)):').replace('M[l]>.002','M[l]>cutoff').replace('  F=f2;W=w2;', '  samples=min((j+1)*hop,len(x))-j*hop\n  work+=n2*samples; retiring+=np.count_nonzero(d2[:n2]==0)*samples; selected+=np.count_nonzero(d2[:n2]>0)*samples; total+=samples\n  F=f2;W=w2;').replace(' return out',' return out,work,retiring,selected,total')
exec(src,globals())
CUTS=[.002,.01,.02,.05,.1,.2]
WTS=[.1,.325,.325,.2,.05];SNRS=[-10,-5,0,5,10]
def main():
 x=noise();q=settings(x,4,8);h=384
 y0=notch_run(x,*q,h,FS);y,*_=retire_run(x,*q,h,FS,.002);assert np.array_equal(y,y0)
 for c in CUTS:retire_run(x,*q,h,FS,c)
 rows=[]
 for rep in range(5):
  for c in (CUTS if rep%2==0 else CUTS[::-1]):
   t=time.perf_counter();y,w,r,a,n=retire_run(x,*q,h,FS,c);elapsed=time.perf_counter()-t
   rows.append(dict(rep=rep,cutoff=c,ms_per_audio_s=1000*elapsed/(len(x)/FS),sections_per_sample=w/n,retiring_per_sample=r/n,active_per_sample=a/n,noise_att_db=20*np.log10(rms(x[FS:])/rms(y[FS:])),relative_error_db=20*np.log10(rms(y[FS:]-y0[FS:])/rms(y0[FS:]))))
 pd.DataFrame(rows).to_csv(ROOT/'timing.csv',index=False)
 print(pd.DataFrame(rows).groupby('cutoff').median(numeric_only=True).to_string(),flush=True)
 prior=pd.read_csv(ROOT.parent/'furnace_stability'/'mixed_acoustic.csv').set_index(['utterance','snr','factor','hop_ms']);rows=[]
 for sp,uid,a in select():
  lead=3*FS;tail=FS;st0=np.pad(a,(lead,tail));v=x[-len(st0):];sl=slice(lead,lead+len(a));pause=slice(lead+len(a)+FS//4,None)
  for snr in SNRS:
   b0=v*rms(a)/rms(v[sl])*10**(-snr/20);m=st0+b0;scale=min(1,.95/np.max(abs(m)));m*=scale;st=st0*scale;b=b0*scale;inp=hashlib.sha256(m.astype('<f4').tobytes()).hexdigest();q=settings(m,4,8);y0=notch_run(m,*q,h,FS);rec=prior.loc[(uid,snr,4,8)];assert inp==rec.input_sha256 and hashlib.sha256(y0.astype('<f4').tobytes()).hexdigest()==rec.output_sha256
   for c in CUTS:
    y,w,r,act,n=retire_run(m,*q,h,FS,c);sy,*_=retire_run(st,*q,h,FS,c);ny,*_=retire_run(b,*q,h,FS,c)
    if c==.002:assert np.array_equal(y,y0)
    rows.append(dict(speaker=sp,utterance=uid,snr=snr,cutoff=c,input_sha256=inp,output_sha256=hashlib.sha256(y.astype('<f4').tobytes()).hexdigest(),sections_per_sample=w/n,retiring_per_sample=r/n,active_per_sample=act/n,pause_att_db=20*np.log10(rms(m[pause])/rms(y[pause])),speech_att_db=20*np.log10(rms(st[sl])/rms(sy[sl])),snr_gain_db=20*np.log10(rms(sy[sl])/rms(ny[sl]))-snr,relative_error_db=20*np.log10(rms(y[sl]-y0[sl])/rms(y0[sl]))))
   pd.DataFrame(rows).to_csv(ROOT/'acoustic.csv',index=False)
  print('speaker',sp,flush=True)
 d=pd.DataFrame(rows);cols=['sections_per_sample','retiring_per_sample','active_per_sample','pause_att_db','speech_att_db','snr_gain_db','relative_error_db'];summary=[]
 for c,g in d.groupby('cutoff'):
  summary.append(dict(cutoff=c,cases=len(g),**{k:np.dot(g.groupby('snr')[k].mean().reindex(SNRS),WTS) for k in cols}))
 pd.DataFrame(summary).to_csv(ROOT/'summary.csv',index=False);print(pd.DataFrame(summary).to_string(index=False),flush=True)
if __name__=='__main__':main()
