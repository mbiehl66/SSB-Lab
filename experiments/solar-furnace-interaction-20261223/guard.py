from run_interaction import *
def jobs():
 old=pd.read_csv(ROOT/'counts.csv');ref=old[(old.condition=='mixed')&(old.method=='solar_then_furnace')].set_index(['utterance','snr']);solref=old[(old.condition=='mixed')&(old.method=='solar')].set_index(['utterance','snr']);fn=noise();sn=solar_source()
 for sp,uid,a in select()[:2]:
  st=np.pad(a,(LEAD,FS));sl=slice(LEAD,LEAD+len(a));pa=slice(LEAD+len(a)+FS//4,None);f0=fn[-len(st):];f0=f0/rms(f0[sl]);s0=loop(sn,len(st),int(sp)*31);s0=s0/rms(s0[sl]);n=f0+s0
  for snr in SNRS:
   z=n*rms(a)/rms(n[sl])*10**(-snr/20);x=st+z;x*=min(1,.95/np.max(abs(x)));h=hashlib.sha256(x.astype('<f4').tobytes()).hexdigest();rec=ref.loc[(uid,snr)];assert h==rec.input_sha256
   f,start,offset,score,support=acquire(x);assert len(f)>0;sol=solar_apply(x,f,start);assert hashlib.sha256(sol.astype('<f4').tobytes()).hexdigest()==solref.loc[(uid,snr)].output_sha256
   q=settings(x,4,8);y0=optimized_run(sol,*q,384,FS);assert hashlib.sha256(y0.astype('<f4').tobytes()).hexdigest()==rec.output_sha256
   F,W,D=q;valid=F>0;after=np.arange(len(F))*384>=start+int(.15*FS);near=np.min(np.abs(F[:,:,None]-f[None,None,:]),axis=2)<=8;drop=valid&after[:,None]&near;qq=[np.zeros_like(t) for t in q]
   for j in range(len(F)):
    keep=valid[j]&~drop[j];k=keep.sum()
    for arr,src in zip(qq,q):arr[j,:k]=src[j,keep]
   for arm,qnew in [('guard8',qq),('residual',settings(sol,4,8))]:
    y=optimized_run(sol,*qnew,384,FS);meta=dict(speaker=sp,utterance=uid,condition='mixed',snr=snr,method=arm,reference=rec.reference,input_sha256=h,output_sha256=hashlib.sha256(y.astype('<f4').tobytes()).hexdigest(),solar_teeth=len(f),lock_s=start/FS,offset_hz=offset,score=score,support=support,mean_furnace_teeth=float(np.count_nonzero(qnew[0])/len(F)),overlap_removed_pct=100*drop.sum()/valid.sum() if arm=='guard8' else None,pause_att_db=20*np.log10(rms(x[pa])/rms(y[pa])))
    yield meta,y[sl].astype('float32')
if __name__=='__main__':
 with ProcessPoolExecutor(max_workers=3,initializer=init) as pool:
  for r in pool.map(recognize,jobs()):print(r['utterance'],r['snr'],r['method'],flush=True)
 d=pd.DataFrame([json.loads(p.read_text()) for p in sorted((ROOT/'cases').glob('*.json'))]);assert len(d)==110 and (d.H+d.S+d.D==d.N).all();assert d.groupby(['utterance','condition','snr']).input_sha256.nunique().eq(1).all();d.to_csv(ROOT/'counts_extended.csv',index=False);g=d.groupby(['condition','method','snr'])[['N','H','S','D','I']].sum();g['WRR']=100*g.H/g.N;g['IR']=100*g.I/g.N;g.to_csv(ROOT/'per_snr_extended.csv');rows=[]
 for (cond,arm),a in d.groupby(['condition','method']):
  b=g.loc[(cond,arm)].reindex(SNRS);rows.append(dict(condition=cond,method=arm,cases=len(a),WRR=float(b.WRR@WTS),IR=float(b.IR@WTS),pause_att_db=float(a.groupby('snr').pause_att_db.mean().reindex(SNRS)@WTS),solar_locks=int(a.lock_s.notna().sum()),avg_solar_teeth=a.solar_teeth.mean(),mean_furnace_teeth=float(a.groupby('snr').mean_furnace_teeth.mean().reindex(SNRS)@WTS),overlap_removed_pct=float(a.groupby('snr').overlap_removed_pct.mean().reindex(SNRS)@WTS)))
 pd.DataFrame(rows).to_csv(ROOT/'summary_extended.csv',index=False);print(pd.DataFrame(rows).to_string(index=False),flush=True)
