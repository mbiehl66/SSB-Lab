import reproduce as r
import run_asr_pilot as p
from sweep import masks,control
import scipy.signal as sig,numpy as np,pandas as pd,concurrent.futures as cf
ROOT=r.ROOT

def task(task):
 s,n,snr=task; mix,meta=p.mix_for(s,n,snr);r.enh.reset();y=r.enh.process(np.pad(mix,(0,800)),8000);y=np.pad(y,(80,0))[:len(mix)];aligned=np.pad(mix,(400,0))[:len(mix)];d=dict(np.load(ROOT/'previous'/f'{s}_{n}_{snr}.npz'));t=d['t'];res=[]
 for cap in [None,15]:
  if cap:
   args=dict(fs=8000,nperseg=256,noverlap=176,window='hann',boundary='zeros',padded=True);_,_,z=sig.stft(y,**args);_,_,x=sig.stft(aligned,**args);z=np.maximum(abs(z),abs(x)*10**(-cap/20))*np.exp(1j*np.angle(z));_,w=sig.istft(z,fs=8000,nperseg=256,noverlap=176,window='hann',boundary=True);w=np.pad(w[:len(y)],(256,0))[:len(y)];d['lag']=656
  else:w=y;d['lag']=400
  q=r.prob(w);lab,quiet,onset=masks(d);power=np.array([np.mean(w[max(0,i-160):i]**2) for i in np.rint(t*8000).astype(int)]);
  for b in [0,1000]:
   g=control(q,.5,500,b,10) if b else np.ones(len(q));db=20*np.log10(g);out=power*g*g;res.append(dict(speaker=s,noise=n,snr=snr,cap='full' if cap is None else str(cap),buffer_ms=b,quiet_power=power[quiet].sum(),quiet_out=out[quiet].sum(),speech_power=power[lab].sum(),speech_out=out[lab].sum(),speech_frames=lab.sum(),speech_attenuated=((db<-3)&lab).sum(),onset_frames=onset.sum(),onset_attenuated=((db<-3)&onset).sum(),quiet_frames=quiet.sum()))
 return res
if __name__=='__main__':
 rows=[]
 with cf.ProcessPoolExecutor(max_workers=2,initializer=r.init) as ex:
  for a in ex.map(task,[(s,n,-5) for n in r.NAMES for s in ['61','121']]):
   rows+=a;pd.DataFrame(rows).to_csv(ROOT/'cap_observations.csv',index=False)
 g=pd.DataFrame(rows).groupby(['noise','cap','buffer_ms']).sum(numeric_only=True).reset_index();g['extra_quiet_db']=10*np.log10(g.quiet_power/g.quiet_out);g['quiet_out_dbfs']=10*np.log10(g.quiet_out/g.quiet_frames);g['speech_attenuated_pct']=100*g.speech_attenuated/g.speech_frames;g['onset_attenuated_pct']=100*g.onset_attenuated/g.onset_frames;g.to_csv(ROOT/'cap_summary.csv',index=False)
