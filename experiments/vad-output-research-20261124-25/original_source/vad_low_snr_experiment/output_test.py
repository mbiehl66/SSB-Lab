import numpy as np, pandas as pd, pathlib
ROOT=pathlib.Path(__file__).resolve().parent
rows=[]
for f in sorted(ROOT.glob('*.npz')):
 s,n,snr=f.stem.split('_');d=dict(np.load(f));p,q,t=d['p'],d['q'],d['t']; lag=d['lag']/8000; # evaluate audible output on delayed clean reference; 50 ms model delay typically
 label=np.interp(t-lag,t,d['label'].astype(float),left=0,right=0)>=.5
 quiet=np.ones(len(t),bool)&(t>.5)
 onset=np.zeros(len(t),bool)
 for a,b in zip(d['starts'],d['ends']):
  quiet &= ~((t>=a+lag-.1)&(t<b+lag+.5)); first=t[(t>=a+lag)&(t<b+lag)&label];
  if len(first): onset |= (t>=first[0])&(t<first[0]+.2)
 quiet &= ~label; onset &= label
 for name,z in [('pre',p),('post',q),('either',np.maximum(p,q))]:
  for threshold in [.1,.2,.35,.5]:
   for hold in [200,500,1000]:
    # decisions at end of previous frame, gain applied to subsequent frame; 10 dB max attenuation
    g=1.; count=0; gains=[]
    for v in z:
     gains.append(g)
     count=count+1 if v<threshold else 0
     target=10**(-10/20) if count*20>=hold else 1.
     g+=(target-g)*(1-np.exp(-20/(200 if target<g else 12)))
    gains=np.array(gains); power=d['outpow']; out=power*gains*gains; db=20*np.log10(gains); rows.append(dict(speaker=s,noise=n,snr=float(snr),method=name,threshold=threshold,hold_ms=hold,quiet_power=power[quiet].sum(),quiet_out=out[quiet].sum(),speech_power=power[label].sum(),speech_out=out[label].sum(),speech_frames=label.sum(),speech_attenuated=((db<-3)&label).sum(),onset_frames=onset.sum(),onset_attenuated=((db<-3)&onset).sum()))
r=pd.DataFrame(rows);r.to_csv(ROOT/'output_observations.csv',index=False)
for grp,fn in [(['snr','method','threshold','hold_ms'],'output_summary.csv'),(['noise','snr','method','threshold','hold_ms'],'output_by_noise.csv')]:
 g=r.groupby(grp).sum(numeric_only=True).reset_index();g['quiet_reduction_db']=10*np.log10(g.quiet_power/g.quiet_out);g['speech_reduction_db']=10*np.log10(g.speech_power/g.speech_out);g['speech_attenuated_pct']=100*g.speech_attenuated/g.speech_frames;g['onset_attenuated_pct']=100*g.onset_attenuated/g.onset_frames;g.to_csv(ROOT/fn,index=False)
