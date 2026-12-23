from study import *
import tarfile,io,soundfile as sf
BP=s.butter(6,[250,2950],fs=FS,btype='bandpass',output='sos')
def bp(x):return s.sosfiltfilt(BP,x)
def select():
 want=['1089','1188','1221','1320','1580','1995'];out=[]
 with tarfile.open(ROOT.parent/'test-clean.tar.gz','r:gz') as tar:
  for member in tar:
   p=pathlib.PurePosixPath(member.name)
   if p.suffix!='.flac' or len(p.parts)<4 or p.parts[-3] not in want:continue
   sp=p.parts[-3];a,sr=sf.read(io.BytesIO(tar.extractfile(member).read()));dur=len(a)/sr
   if not 4.5<=dur<=6.5:continue
   want.remove(sp);a=bp(s.resample_poly(a,FS//sr,1));a=a*.05/rms(a);out.append((sp,p.stem,a))
   if not want:break
 assert len(out)==6,len(out);return out

def main():
 x=noise();rows=[];snrs=[-10,-5,0,5,10];weights=[.1,.325,.325,.2,.05];arms=[(1,8),(1,16),(1,32),(4,8),(4,16),(4,32)]
 for sp,uid,a in select():
  lead=3*FS;tail=FS;st0=np.pad(a,(lead,tail));v=x[-len(st0):];sl=slice(lead,lead+len(a));pause=slice(lead+len(a)+FS//4,None)
  for snr in snrs:
   b0=v*rms(a)/rms(v[sl])*10**(-snr/20);m=st0+b0;scale=min(1,.95/np.max(abs(m)));m*=scale;st=st0*scale;b=b0*scale;inp=hashlib.sha256(m.astype('<f4').tobytes()).hexdigest()
   for fac,ms in arms:
    q=settings(m,fac,ms);h=48*ms;y,sy,ny=(notch_run(z,*q,h,FS) for z in (m,st,b));rows.append(dict(speaker=sp,utterance=uid,snr=snr,factor=fac,hop_ms=ms,input_sha256=inp,output_sha256=hashlib.sha256(y.astype('<f4').tobytes()).hexdigest(),pause_att_db=20*np.log10(rms(m[pause])/rms(y[pause])),speech_att_db=20*np.log10(rms(st[sl])/rms(sy[sl])),snr_gain_db=20*np.log10(rms(sy[sl])/rms(ny[sl]))-snr))
   pd.DataFrame(rows).to_csv(ROOT/'mixed_acoustic.csv',index=False)
  print('speaker done',sp,uid,flush=True)
 d=pd.DataFrame(rows);out=[]
 for (fac,ms),g in d.groupby(['factor','hop_ms']):
  r=dict(factor=fac,hop_ms=ms,cases=len(g));
  for k in ['pause_att_db','speech_att_db','snr_gain_db']:r[k]=np.dot(g.groupby('snr')[k].mean().reindex(snrs),weights)
  out.append(r)
 pd.DataFrame(out).to_csv(ROOT/'mixed_summary.csv',index=False);print(pd.DataFrame(out).to_string(index=False),flush=True)
if __name__=='__main__':main()
