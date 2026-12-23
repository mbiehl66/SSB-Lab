import optimize as o
from optimize import *
import pathlib, sys, itertools
# Generate new causal runner from unchanged archived runner. Preserve exact stable
# slot ordering and matching; independently control coefficient ramp and width.
src=inspect.getsource(notch_run.py_func).replace('def notch_run(x, freqs, widths, depths, hop, fs):','def smooth_run(x, freqs, widths, depths, hop, fs, ramp, adapt):')
src=src.replace('n2=0\n  for k','n2=0;slots=np.full(60,1000);oldf=np.zeros(60);oldw=np.zeros(60)\n  for k')
src=src.replace('claimed[match]=True;m2','slots[n2]=match;oldf[n2]=F[match];oldw[n2]=W[match];claimed[match]=True;m2')
src=src.replace('f2[n2]=F[l];','slots[n2]=l;oldf[n2]=F[l];oldw[n2]=W[l];f2[n2]=F[l];')
src=src.replace('F=f2;W=w2;D=d2;M=m2;Z1=z12;Z2=z22;n=n2','order=np.argsort(slots[:n2]);F=f2[order];W=w2[order];D=d2[order];M=m2[order];Z1=z12[order];Z2=z22[order];oldf=oldf[order];oldw=oldw[order];n=n2\n  for k in range(n):\n   if adapt and D[k]>0:\n    if oldf[k]>0: W[k]=min(80,max(8,(W[k]-4)*.5+4+2*abs(F[k]-oldf[k])))\n    else: W[k]=min(80,W[k])')
src=src.replace('a2=np.zeros(n)','a2=np.zeros(n);b0old=np.zeros(n);b1old=np.zeros(n);a2old=np.zeros(n)')
src=src.replace('a2[k]=(1-a)/(1+a)','a2[k]=(1-a)/(1+a)\n   if oldf[k]>0:\n    ww=2*np.pi*oldf[k]/fs;a=np.sin(ww)*oldw[k]/(2*oldf[k]);b0old[k]=1/(1+a);b1old[k]=-2*np.cos(ww)/(1+a);a2old[k]=(1-a)/(1+a)\n   else: b0old[k]=b0[k];b1old[k]=b1[k];a2old[k]=a2[k]')
src=src.replace('y=x[t]','y=x[t];q=min(1.,(t-j*hop+1)/max(1,ramp))')
src=src.replace('M[k]+=alpha*(D[k]-M[k]);ny=b0[k]*y+Z1[k];Z1[k]=b1[k]*y-b1[k]*ny+Z2[k];Z2[k]=b0[k]*y-a2[k]*ny;', 'c0=b0old[k]+q*(b0[k]-b0old[k]);c1=b1old[k]+q*(b1[k]-b1old[k]);c2=a2old[k]+q*(a2[k]-a2old[k]);M[k]+=alpha*(D[k]-M[k]);ny=c0*y+Z1[k];Z1[k]=c1*y-c1*ny+Z2[k];Z2[k]=c0*y-c2*ny;')
exec(src,globals())
CFG2={'ramp2':(96,False),'ramp8':(384,False),'adaptive':(1,True),'adaptive_ramp8':(384,True)}
# Fresh test speakers not used in the preceding furnace studies; sample selection by duration and speaker ID only.
def select_new(cohort):
 if cohort=='dev':return [v for v in select_speech() if v[0]=='dev-clean']
 root=ROOT/'speech'/'LibriSpeech'/'test-clean';out=[]
 for sp in ['1089','1188','1221','1320','1580','1995']:
  for p in sorted((root/sp).rglob('*.trans.txt')):
   for line in p.read_text().splitlines():
    uid,ref=line.split(' ',1);f=p.parent/(uid+'.flac');info=sf.info(f)
    if 4.5<=info.duration<=6.5 and len(ref.split())>=12:
     a,sr=sf.read(f);a=bp(s.resample_poly(a,FS//sr,1));a=a*.05/rms(a);out.append(('test-clean',sp,uid,ref,a));break
   else:continue
   break
 assert len(out)==6
 return out

def newcases(cohort):
 noise=[bp(load(name)[4800:-4800]) for name in sources]
 for split,sp,uid,ref,a in select_new(cohort):
  lead=3*FS;tail=FS;size=lead+len(a)+tail;target=np.pad(a,(lead,tail))
  for ni,src in enumerate(noise[:1],1):
   start=0 if cohort=='dev' else len(src)-size;v=src[start:start+size].copy();assert len(v)==size
   for snr in SNR:
    b=v*(rms(a)/rms(v[lead:lead+len(a)]))*10**(-snr/20);x=target+b;scale=min(1,.95/np.max(abs(x)));x*=scale;st=target*scale;bn=b*scale
    meta=dict(cohort=cohort,speaker=sp,utterance=uid,reference=ref,recording=ni,source_start_s=start/FS,snr=snr,input_sha256=hashlib.sha256(x.astype('<f4').tobytes()).hexdigest())
    yield meta,x,st,bn,slice(lead,lead+len(a)),slice(lead+len(a)+int(.25*FS),len(x))

def job(data):
 meta,x,st,bn,sl,pause,arms=data;p=prepare(x);params=configure(p,CFG['stable']);out=[]
 for m in arms:
  if m=='off':y,sy,ny=x,st,bn
  elif m=='baseline':y,sy,ny=(notch_run(v,*params,384,FS) for v in (x,st,bn))
  elif m=='stable':y,sy,ny=(notch_stable(v,*params,384,FS) for v in (x,st,bn))
  else:y,sy,ny=(smooth_run(v,*params,384,FS,*CFG2[m]) for v in (x,st,bn))
  g=10*np.log10((rms(sy[sl])/rms(ny[sl]))**2)-meta['snr'];r=dict(meta,method=m,output_sha256=hashlib.sha256(y.astype('<f4').tobytes()).hexdigest(),pause_att=20*np.log10(rms(x[pause])/rms(y[pause])),speech_att=20*np.log10(rms(st[sl])/rms(sy[sl])),snr_gain=g)
  out.append(score((r,y[sl].astype('float32'))))
 return out

def main():
 stage=sys.argv[1];arms=sys.argv[2].split(',');cohort='dev' if stage=='dev' else 'validation';path=ROOT/stage;path.mkdir(exist_ok=True)
 dummy=np.zeros((2,48));x=np.zeros(768);notch_run(x,dummy,dummy,dummy,384,FS);notch_stable(x,dummy,dummy,dummy,384,FS);smooth_run(x,dummy,dummy,dummy,384,FS,384,True);detect_raw(np.full((2,2049),-100.),FS/4096)
 jobs=[(*a,arms) for a in newcases(cohort)];print('jobs',len(jobs),'arms',arms,flush=True)
 with ProcessPoolExecutor(max_workers=4,initializer=initialize) as pool:
  futures={pool.submit(job,a):i for i,a in enumerate(jobs)}
  from concurrent.futures import as_completed
  for f in as_completed(futures):
   i=futures[f];rows=f.result();tmp=path/f'{i:02d}.tmp';with_write(tmp,rows);tmp.rename(path/f'{i:02d}.csv');print(stage,i,len(rows),flush=True)
 d=pd.concat([pd.read_csv(p) for p in sorted(path.glob('*.csv'))],ignore_index=True);assert len(d)==len(jobs)*len(arms);assert (d.N==d.H+d.S+d.D).all();assert not d.duplicated(['speaker','recording','snr','method']).any();d.to_csv(ROOT/f'{stage}.csv',index=False);sm=summarize(d);sm.to_csv(ROOT/f'{stage}_summary.csv',index=False);print(sm.to_string(index=False),flush=True)
if __name__=='__main__':main()
