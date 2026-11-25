from replay import *
rows=[]
for split,src in [('development',S),('validation',O/'holdout')]:
 for f in sorted(src.glob('frames_*.npz')):
  d=np.load(f);p,pr,t,turn,on,b=[d[k] for k in ['p','prob','t','turn','on','bounds']];noise,contrast=f.stem.split('_')[1:];g=speechgain(p[0],pr[0]);r=maximum_filter1d(10*np.log10(np.maximum(p[1],1e-20)/np.maximum(p[2],1e-20)),3,origin=1,mode='nearest');raw=10*np.log10(np.maximum(uniform_filter1d(p[2],5,origin=2,mode='nearest'),1e-20));e=raw-np.median(raw[(t>=2)&(t<3.9)]);guard=(pr[1]>=.2)|(r>=-65)|((pr[0]>=.2)&(e>=1));q=(t>=b[0,1]/FS+.25)&(t<b[1,0]/FS-.1);q2=(t>=b[1,1]/FS+.1)&(t<b[2,0]/FS-.1);tail=(t>=b[2,1]/FS+2)&(t<b[2,1]/FS+5);weak=turn[1];db=lambda x:10*np.log10(max(float(x),1e-20))-.691
  deep=gate(g,guard,35,5,15,20,0);short=gate(g,guard,15,5,15,20,3)
  for cap in [0,1,2,2.5]:
   pg=np.minimum(deep,np.maximum(short,10**(-cap/20)));out=p[0]*g*g*pg*pg;rows.append(dict(split=split,noise=noise,contrast=int(contrast),cap=cap,pause_lufs=db(out[q].mean()),short07_lufs=db(out[q2].mean()),tail_lufs=db(out[tail].mean()),weak_lufs=db(out[weak].mean()),weak_affected=100*np.mean(pg[weak]<10**(-3/20)),onset_affected=100*np.mean(pg[on.any(axis=0)]<10**(-3/20)),weak_onset_affected=100*np.mean(pg[on[1]]<10**(-3/20)),weak_loss_db=-10*np.log10(np.mean(pg[weak]**2))))
a=pd.DataFrame(rows);a.to_csv(O/'hybrid_observations.csv',index=False);a.groupby(['split','cap'],as_index=False).mean(numeric_only=True).to_csv(O/'hybrid_summary.csv',index=False);print(pd.read_csv(O/'hybrid_summary.csv').round(2).to_string(index=False))
