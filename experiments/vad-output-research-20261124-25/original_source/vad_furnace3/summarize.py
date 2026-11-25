import numpy as np,pandas as pd, pathlib,sys
from scipy.ndimage import maximum_filter1d
ROOT=pathlib.Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT.parent/'vad_buffer_pilot'));from sweep import control
records=[];rows=[];outs=[];diag=[]
for f in sorted((ROOT/'frames').glob('*.npz')):
 d=dict(np.load(f));s,n,v=f.stem.split('_');v=int(v);diag.append(dict(speaker=s,noise=n,snr=v,lines=float(d['mean_lines']),lock=float(d['lock_fraction']),attenuation=float(d['notch_noise_db'])))
 for p in ['raw','comb','dpdf','comb_dpdf']:
  z=d[p+'_p'];lab=d[p+'_lab'];q=d[p+'_quiet'];on=d[p+'_onset'];power=d[p+'_power'];
  for hold in [0,200,500]:
   h=maximum_filter1d(z,size=hold//20+1,origin=hold//40,mode='constant') if hold else z
   records.append((s,n,v,p,hold,h,lab,q))
  for th in [.2,.35,.5,.65,.8]:
   for buf in [500,1000]:
    g=control(z,th,500,buf,10); a=20*np.log10(g)<-3
    outs.append(dict(speaker=s,noise=n,snr=v,path=p,threshold=th,buffer=buf,noise_power=power[q].sum(),output_power=(power*g*g)[q].sum(),speech_frames=lab.sum(),speech_attenuated=(a&lab).sum(),onset_frames=on.sum(),onset_attenuated=(a&on).sum()))
for s,n,v,p,hold,z,lab,q in records:
 train=np.concatenate([a[5][a[7]] for a in records if a[0]!=s and a[1:5]==(n,v,p,hold)])
 for method,th in [('fixed',.5),('local5',np.nextafter(np.quantile(train,.95),np.inf))]:
  y=z>=th;rows.append(dict(speaker=s,noise=n,snr=v,path=p,hold=hold,method=method,threshold=th,tp=(y&lab).sum(),fn=(~y&lab).sum(),fp=(y&q).sum(),tn=(~y&q).sum()))
r=pd.DataFrame(rows);r.to_csv(ROOT/'detection_observations.csv',index=False);g=r.groupby(['noise','snr','path','hold','method'])[['tp','fn','fp','tn']].sum().reset_index();g['recall']=100*g.tp/(g.tp+g.fn);g['fpr']=100*g.fp/(g.fp+g.tn);g.to_csv(ROOT/'detection_summary.csv',index=False)
o=pd.DataFrame(outs);o.to_csv(ROOT/'output_observations.csv',index=False);o=o.groupby(['noise','snr','path','threshold','buffer']).sum(numeric_only=True).reset_index();o['extra_db']=10*np.log10(o.noise_power/o.output_power);o['speech_pct']=100*o.speech_attenuated/o.speech_frames;o['onset_pct']=100*o.onset_attenuated/o.onset_frames;o.to_csv(ROOT/'output_summary.csv',index=False)
d=pd.DataFrame(diag);d.to_csv(ROOT/'tracker_observations.csv',index=False);print(d.groupby(['noise','snr'])[['lines','lock','attenuation']].mean().round(2).to_string());print(g[(g.hold==500)&(g.method=='local5')].pivot(index=['noise','snr'],columns='path',values=['recall','fpr']).round(2).to_string());print(o[(o.threshold==.5)&(o.buffer==1000)][['noise','snr','path','extra_db','speech_pct','onset_pct']].round(2).to_string(index=False))
