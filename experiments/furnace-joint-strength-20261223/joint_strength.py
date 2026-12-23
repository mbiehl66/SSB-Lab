import os
for k in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS']: os.environ[k]='1'
import pathlib,sys,hashlib,json,time,ctypes as C
ROOT=pathlib.Path(__file__).resolve().parent
for d in ['furnace_stability','furnace_wrr','furnace_retirement']:sys.path.insert(0,str(ROOT.parent/d))
from test import retire_run
from run import counts,init,select,noise,rms,FS,np,pd,s,settings,notch_run
import run
from study import detect
from scipy import fft
from concurrent.futures import ProcessPoolExecutor
from collections import deque
WTS=pd.Series({-10:.1,-5:.325,0:.325,5:.2,10:.05})
LEVELS={-10:13,-5:10,0:8,5:5,10:3}
ARMS=[('mvdr',0),('comb25_mvdr',.25),('comb50_mvdr',.5),('comb100_mvdr',1)]
LIB=C.CDLL(str(ROOT/'mvdr.so')); LIB.frames.argtypes=[C.c_void_p,C.c_void_p,C.c_uint,C.c_uint];LIB.frames.restype=None

def mvdr(x,level):
 _,_,a=s.stft(x.astype('float32'),fs=8000,window='hann',nperseg=256,noverlap=192,boundary='zeros',padded=True)
 a=np.ascontiguousarray(a.T,dtype=np.complex64);b=np.empty_like(a)
 LIB.frames(a.ctypes.data,b.ctypes.data,len(a),level)
 _,y=s.istft(b.T,fs=8000,window='hann',nperseg=256,noverlap=192,boundary=True)
 return y[:len(x)]

def q8(x):
 n=1024;hop=128
 fr=np.lib.stride_tricks.sliding_window_view(np.pad(x,(n,0)),n)[::hop][:int(np.ceil(len(x)/hop))]
 mag=abs(fft.rfft(fr*np.blackman(n),axis=1))/n
 return detect(20*np.log10(s.lfilter([.96],[1,-.04],mag,axis=0)+1e-12),8000/n)

def h(x):return hashlib.sha256(x.astype('<f4').tobytes()).hexdigest()

def recognize(job):
 meta,y=job; seg,_=run.model.transcribe(s.resample_poly(y,2,1).astype('float32'),beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False,language='en')
 hyp=' '.join(z.text.strip() for z in seg);N,H,S,D,I=counts(meta['reference'],hyp)
 row=dict(meta,hypothesis=hyp,N=N,H=H,S=S,D=D,I=I)
 p=ROOT/'cases'/f"{meta['utterance']}_{meta['snr']}_{meta['method']}.json"; tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(row));tmp.replace(p);return row

def inputs():
 x=noise();old=pd.read_csv(ROOT.parent/'furnace_wrr'/'counts.csv');base=old[old.method=='12k_8ms'].set_index(['utterance','snr'])
 for sp,uid,a in select():
  lead=3*FS;st=np.pad(a,(lead,FS));v=x[-len(st):];sl=slice(lead,lead+len(a))
  for snr in WTS.index:
   b=v*rms(a)/rms(v[sl])*10**(-snr/20);m=st+b;scale=min(1,.95/np.max(abs(m)));m*=scale;rec=base.loc[(uid,snr)];assert h(m)==rec.input_sha256
   yield sp,uid,int(snr),m,st*scale,b*scale,sl,rec.reference

def cap():
 x=noise();arms=[('original',1,.002,48),('decimated',4,.002,48),('retire05',4,.05,48),('cap16',4,.05,16),('cap12',4,.05,12)]
 rows=[]
 for _,fac,c,k in arms:
  q=settings(x,fac,8);retire_run(x,*[z[:,:k].copy() for z in q],384,FS,c)
 for i in range(5):
  for name,fac,c,k in (arms if i%2==0 else arms[::-1]):
   t=time.perf_counter();q=settings(x,fac,8);q=tuple(z[:,:k].copy() for z in q);t1=time.perf_counter();y,w,r,a,n=retire_run(x,*q,384,FS,c);t2=time.perf_counter();rows.append(dict(rep=i,method=name,detector_ms_per_s=1000*(t1-t)/(len(x)/FS),cascade_ms_per_s=1000*(t2-t1)/(len(x)/FS),total_ms_per_s=1000*(t2-t)/(len(x)/FS),sections_per_sample=w/n,selected_per_sample=a/n,pause_att_db=20*np.log10(rms(x[FS:])/rms(y[FS:]))))
 pd.DataFrame(rows).to_csv(ROOT/'timing.csv',index=False);print(pd.DataFrame(rows).groupby('method').median(numeric_only=True).to_string(),flush=True)
 rows=[]
 for sp,uid,snr,m,st,b,sl,ref in inputs():
  q=settings(m,4,8);pause=slice(sl.stop+FS//4,None)
  for k in [48,16,12]:
   qq=tuple(z[:,:k].copy() for z in q);y,w,r,a,n=retire_run(m,*qq,384,FS,.05);sy,*_=retire_run(st,*qq,384,FS,.05);ny,*_=retire_run(b,*qq,384,FS,.05)
   rows.append(dict(speaker=sp,utterance=uid,snr=snr,cap=k,input_sha256=h(m),output_sha256=h(y),sections=w/n,selected=a/n,pause_att=20*np.log10(rms(m[pause])/rms(y[pause])),speech_att=20*np.log10(rms(st[sl])/rms(sy[sl])),snr_gain=20*np.log10(rms(sy[sl])/rms(ny[sl]))-snr))
  pd.DataFrame(rows).to_csv(ROOT/'cap_acoustic.csv',index=False)
 d=pd.DataFrame(rows);out=[]
 for k,g in d.groupby('cap'):out.append(dict(cap=k,cases=len(g),**{col:(g.groupby('snr')[col].mean()*WTS).sum() for col in ['sections','selected','pause_att','speech_att','snr_gain']}))
 pd.DataFrame(out).to_csv(ROOT/'cap_summary.csv',index=False);print(pd.DataFrame(out).to_string(index=False),flush=True)

def jobs():
 speakers=set()
 for sp,uid,snr,m,st,b,sl,ref in inputs():
  if sp not in speakers and len(speakers)==4:break
  speakers.add(sp);x=s.resample_poly(m,1,6);a=sl.start//6;end=a+int(np.ceil((sl.stop-sl.start)/6));pause=slice(end+2000,None)
  q=q8(x);y0=notch_run(x,*q,128,8000);assert np.max(np.abs(mvdr(x,0)-x))<1e-6
  for name,wet in ARMS:
   p=ROOT/'cases'/f'{uid}_{snr}_{name}.json'
   if p.exists():continue
   z=x+wet*(y0-x);y=mvdr(z,LEVELS[snr]);meta=dict(speaker=sp,utterance=uid,snr=snr,method=name,wet=wet,level=LEVELS[snr],reference=ref,input_sha256=h(x),comb_output_sha256=h(z),output_sha256=h(y),pause_att=20*np.log10(rms(x[pause])/rms(y[pause])))
   yield meta,y[a:end]

def summarize():
 d=pd.DataFrame([json.loads(p.read_text()) for p in sorted((ROOT/'cases').glob('*.json'))]);d.to_csv(ROOT/'counts_partial.csv',index=False)
 if len(d)!=80:return
 assert not d.duplicated(['utterance','snr','method']).any() and ((d.H+d.S+d.D)==d.N).all() and d.groupby(['utterance','snr']).input_sha256.nunique().eq(1).all() and d.groupby(['utterance','snr']).method.nunique().eq(4).all()
 d.to_csv(ROOT/'counts.csv',index=False);a=d.groupby(['method','snr'])[['N','H','S','D','I']].sum();a['WRR']=100*a.H/a.N;a['IR']=100*a.I/a.N;a.to_csv(ROOT/'per_snr.csv');rows=[]
 for name,g in d.groupby('method'):
  p=a.loc[name];rows.append(dict(method=name,cases=len(g),weighted_WRR=(p.WRR*WTS).sum(),weighted_IR=(p.IR*WTS).sum(),pause_att=(g.groupby('snr').pause_att.mean()*WTS).sum()))
 pd.DataFrame(rows).to_csv(ROOT/'summary.csv',index=False);print(pd.DataFrame(rows).to_string(index=False),flush=True)

def main():
 (ROOT/'cases').mkdir(exist_ok=True)
 with ProcessPoolExecutor(max_workers=4,initializer=init) as pool:
  pending=deque();it=iter(jobs())
  for _ in range(8):
   j=next(it,None)
   if j is not None:pending.append(pool.submit(recognize,j))
  while pending:
   result=pending.popleft().result();print('completed',result['utterance'],result['snr'],result['method'],flush=True)
   j=next(it,None)
   if j is not None:pending.append(pool.submit(recognize,j))
 summarize()
if __name__=='__main__':
 if sys.argv[1]=='cap':cap()
 else:main()
