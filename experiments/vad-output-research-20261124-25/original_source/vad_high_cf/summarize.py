import numpy as np,pandas as pd,pathlib,sys
from scipy.ndimage import maximum_filter1d
ROOT=pathlib.Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT.parent/'vad_buffer_pilot'));from sweep import control
rows=[];outs=[];records=[]
for f in sorted((ROOT.parent/'vad_furnace3'/'frames').glob('*.npz')):
 d=dict(np.load(f));s,n,v=f.stem.split('_');v=int(v)
 for p in ['raw','comb','dpdf','comb_dpdf']:
  records.append((s,v,p,*[d[p+'_'+k] for k in ['p','power','lab','quiet','onset']]))
for f in sorted(list((ROOT/'frames').glob('*.npz'))+list((ROOT.parent/'vad_furnace3_cf'/'frames').glob('*.npz'))):
 d=dict(np.load(f));s,v,p=f.stem.split('_',2)
 if not p.split('_')[-1].startswith('0-'):continue
 records.append((s,int(v),p,*[d[k] for k in ['p','power','lab','quiet','onset']]))
held=[(s,v,p,maximum_filter1d(z,size=26,origin=12,mode='constant'),lab,q) for s,v,p,z,power,lab,q,on in records] # 26 even origin=12 -> includes one future? use 25 odd + 12 = exact 500ms including current? previous size26 origin12 yields trailing 25 and current
for s,v,p,z,lab,q in held:
 train=[a[3][a[5]] for a in held if a[0]!=s and a[1:3]==(v,p)]
 if not train:continue
 for method,th in [('fixed',.5),('local5',np.nextafter(np.quantile(np.concatenate(train),.95),np.inf))]:
  y=z>=th;rows.append(dict(speaker=s,snr=v,path=p,method=method,threshold=th,tp=(y&lab).sum(),fn=(~y&lab).sum(),fp=(y&q).sum(),tn=(~y&q).sum()))
for s,v,p,z,power,lab,q,on in records:
 for th in [.2,.35,.5,.65,.8]:
  for buf in [500,1000]:
   g=control(z,th,500,buf,10);a=20*np.log10(g)<-3
   outs.append(dict(speaker=s,snr=v,path=p,threshold=th,buffer=buf,quiet_n=q.sum(),noise_power=power[q].sum(),output_power=(power*g*g)[q].sum(),speech_frames=lab.sum(),speech_attenuated=(a&lab).sum(),onset_frames=on.sum(),onset_attenuated=(a&on).sum()))
r=pd.DataFrame(rows);r.to_csv(ROOT/'detection_observations.csv',index=False);g=r.groupby(['snr','path','method']).agg(n=('speaker','nunique'),tp=('tp','sum'),fn=('fn','sum'),fp=('fp','sum'),tn=('tn','sum')).reset_index();g['recall']=100*g.tp/(g.tp+g.fn);g['fpr']=100*g.fp/(g.fp+g.tn);g.to_csv(ROOT/'detection_summary.csv',index=False)
o=pd.DataFrame(outs);o.to_csv(ROOT/'output_observations.csv',index=False);o=o.groupby(['snr','path','threshold','buffer']).sum(numeric_only=True).reset_index();o['extra_db']=10*np.log10(o.noise_power/o.output_power);o['out_dbfs']=10*np.log10(o.output_power/o.quiet_n);o['speech_pct']=100*o.speech_attenuated/o.speech_frames;o['onset_pct']=100*o.onset_attenuated/o.onset_frames;o.to_csv(ROOT/'output_summary.csv',index=False)
print(g[(g.method=='local5')&(g.n==6)].pivot(index='path',columns='snr',values=['recall','fpr']).round(1).to_string());print(o[(o.threshold==.5)&(o.buffer==1000)].pivot(index='path',columns='snr',values=['extra_db','out_dbfs','speech_pct','onset_pct']).round(2).to_string())
