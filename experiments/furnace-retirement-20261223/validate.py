import os
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1';os.environ['MKL_NUM_THREADS']='1'
import pathlib,sys,json,hashlib
ROOT=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'furnace_wrr'))
from test import retire_run
from run import counts,init,settings,notch_run,select,noise,rms,FS,np,pd,s
import run
from concurrent.futures import ProcessPoolExecutor
from collections import deque
ARMS=[(.02,'retire02'),(.05,'retire05')]
WEIGHTS=pd.Series({-10:.1,-5:.325,0:.325,5:.2,10:.05})
def recognize(job):
 meta,y=job;seg,_=run.model.transcribe(s.resample_poly(y,1,3).astype('float32'),beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False,language='en');hyp=' '.join(z.text.strip() for z in seg);N,H,S,D,I=counts(meta['reference'],hyp);result=dict(meta,hypothesis=hyp,N=N,H=H,S=S,D=D,I=I)
 p=ROOT/'cases'/f"{meta['utterance']}_{meta['snr']}_{meta['method']}.json";tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(result));tmp.replace(p);return result
def jobs():
 x=noise();clips=select();old=pd.read_csv(ROOT.parent/'furnace_wrr'/'counts.csv');base=old[old.method=='12k_8ms'].set_index(['utterance','snr']);assert len(base)==30
 for sp,uid,a in clips:
  lead=3*FS;tail=FS;st0=np.pad(a,(lead,tail));v=x[-len(st0):];sl=slice(lead,lead+len(a));pause=slice(lead+len(a)+FS//4,None)
  for snr in WEIGHTS.index:
   rec=base.loc[(uid,snr)];b0=v*rms(a)/rms(v[sl])*10**(-snr/20);m=st0+b0;scale=min(1,.95/np.max(abs(m)));m*=scale;inp=hashlib.sha256(m.astype('<f4').tobytes()).hexdigest();q=settings(m,4,8);y0=notch_run(m,*q,384,FS);assert inp==rec.input_sha256 and hashlib.sha256(y0.astype('<f4').tobytes()).hexdigest()==rec.output_sha256
   assert np.array_equal(retire_run(m,*q,384,FS,.002)[0],y0)
   for c,name in ARMS:
    if (ROOT/'cases'/f'{uid}_{snr}_{name}.json').exists():continue
    y,w,r,act,n=retire_run(m,*q,384,FS,c);sy,*_=retire_run(st0*scale,*q,384,FS,c);ny,*_=retire_run(b0*scale,*q,384,FS,c)
    meta=dict(speaker=sp,utterance=uid,snr=int(snr),method=name,reference=rec.reference,input_sha256=inp,output_sha256=hashlib.sha256(y.astype('<f4').tobytes()).hexdigest(),sections_per_sample=w/n,retiring_per_sample=r/n,active_per_sample=act/n,pause_att_db=20*np.log10(rms(m[pause])/rms(y[pause])),speech_att_db=20*np.log10(rms((st0*scale)[sl])/rms(sy[sl])),snr_gain_db=20*np.log10(rms(sy[sl])/rms(ny[sl]))-snr,relative_error_db=20*np.log10(rms(y[sl]-y0[sl])/rms(y0[sl])))
    yield meta,y[sl].astype('float32')
def summarize():
 old=pd.read_csv(ROOT.parent/'furnace_wrr'/'counts.csv');old=old[old.method.isin(['off','original','12k_8ms'])]; acoustic=pd.read_csv(ROOT.parent/'furnace_stability'/'mixed_acoustic.csv');acoustic=acoustic[(acoustic.factor==4)&(acoustic.hop_ms==8)];old=old.merge(acoustic[['utterance','snr','pause_att_db','speech_att_db','snr_gain_db']].assign(method='12k_8ms'),on=['utterance','snr','method'],how='left')
 new=pd.DataFrame([json.loads(p.read_text()) for p in sorted((ROOT/'cases').glob('*.json'))]);d=pd.concat([old,new],ignore_index=True);assert not d.duplicated(['utterance','snr','method']).any();assert ((d.H+d.S+d.D)==d.N).all();assert d.groupby(['utterance','snr']).input_sha256.nunique().eq(1).all();complete=d.groupby(['utterance','snr']).method.nunique();print('new cases',len(new),'matched',sum(complete==5),flush=True)
 if len(new)!=60:return
 assert len(d)==150 and (complete==5).all();d.to_csv(ROOT/'validation_counts.csv',index=False);a=d.groupby(['method','snr'])[['N','H','S','D','I']].sum();a['WRR']=100*a.H/a.N;a['IR']=100*a.I/a.N;a.to_csv(ROOT/'per_snr.csv');rows=[]
 for name,g in d.groupby('method'):
  p=a.loc[name];row=dict(method=name,cases=len(g),weighted_WRR=(p.WRR*WEIGHTS).sum(),weighted_IR=(p.IR*WEIGHTS).sum())
  for col in ['sections_per_sample','retiring_per_sample','active_per_sample','pause_att_db','speech_att_db','snr_gain_db','relative_error_db']:
   v=g.groupby('snr')[col].mean().reindex(WEIGHTS.index);row[col]=float((v*WEIGHTS).sum()) if v.notna().all() else np.nan
  rows.append(row)
 summary=pd.DataFrame(rows);summary.to_csv(ROOT/'validation_summary.csv',index=False);print(summary.to_string(index=False),flush=True)
def main():
 (ROOT/'cases').mkdir(exist_ok=True)
 with ProcessPoolExecutor(max_workers=3,initializer=init) as pool:
  it=iter(jobs());pending=deque()
  for _ in range(6):
   j=next(it,None)
   if j is not None:pending.append(pool.submit(recognize,j))
  while pending:
   result=pending.popleft().result();print('completed',result['utterance'],result['snr'],result['method'],flush=True)
   j=next(it,None)
   if j is not None:pending.append(pool.submit(recognize,j))
 summarize()
if __name__=='__main__':main()
