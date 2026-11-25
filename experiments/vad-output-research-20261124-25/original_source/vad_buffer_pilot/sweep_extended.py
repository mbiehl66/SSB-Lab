import numpy as np,pandas as pd,pathlib
from scipy.ndimage import maximum_filter1d
from scipy.signal import lfilter
ROOT=pathlib.Path(__file__).resolve().parent
# trailing hold plus forward lookahead. gain calculated on source-content timeline. A 20-ms frame is available only at frame end; one frame safety allowance.
def control(z,th,hold,buf,depth):
    n=hold//20; b=buf//20; active=z>=th
    # frame end p[k] is available before playing k only with >=20ms buffer.
    # future horizon b-1; with zero buffer use previous frame.
    lag=np.r_[False,active[:-1]]
    held=maximum_filter1d(lag.astype(np.uint8),size=n+1,origin=(n+1)//2 if (n+1)%2 else (n+1)//2-1,mode='constant')>0
    if b:
        # future evidence only opens; it never accelerates closing.
        ahead=maximum_filter1d(lag.astype(np.uint8),size=b+1,origin=-(b+1)//2 if (b+1)%2==0 else -((b+1)//2),mode='constant')>0
        held|=ahead
    floor=10**(-depth/20); g=1.; gs=[]; aopen=1-np.exp(-20/12); aclose=1-np.exp(-20/200)
    for a in held:
        target=1. if a else floor
        g+=(target-g)*(aopen if a else aclose);gs.append(g)
    return np.array(gs)
def masks(d):
    t=d['t'];lag=float(d['lag'])/8000; label=np.interp(t-lag,t,d['label'].astype(float),left=0,right=0)>=.5
    quiet=(t>.5);onset=np.zeros(len(t),bool)
    for a,b in zip(d['starts'],d['ends']):
        quiet &= ~((t>=a+lag-.1)&(t<b+lag+.5)); first=t[(t>=a+lag)&(t<b+lag)&label]
        if len(first):onset|=(t>=first[0])&(t<first[0]+.2)
    return label,quiet&~label,onset&label
def evaluate(files):
 rows=[]
 for f in files:
    s,n,snr=f.stem.split('_'); d=dict(np.load(f)); label,quiet,onset=masks(d);power=d['outpow'];z=d['q']
    for th in [.2,.35,.5,.65]:
     for hold in [500,1000]:
      for buf in [500,750,1000]:
       for depth in [5,10,15]:
        g=control(z,th,hold,buf,depth);out=power*g*g; db=20*np.log10(g)
        rows.append(dict(speaker=s,noise=n,snr=float(snr),threshold=th,hold_ms=hold,buffer_ms=buf,depth_db=depth,quiet_power=power[quiet].sum(),quiet_out=out[quiet].sum(),speech_power=power[label].sum(),speech_out=out[label].sum(),speech_frames=label.sum(),speech_attenuated=((db<-3)&label).sum(),onset_frames=onset.sum(),onset_attenuated=((db<-3)&onset).sum()))
 return pd.DataFrame(rows)
def summarize(r,prefix):
 r.to_csv(ROOT/f'{prefix}_observations.csv',index=False)
 for by,fn in [([], 'summary'),(['noise'],'by_noise')]:
    g=r.groupby(by+['snr','threshold','hold_ms','buffer_ms','depth_db']).sum(numeric_only=True).reset_index();g['quiet_reduction_db']=10*np.log10(g.quiet_power/g.quiet_out);g['speech_reduction_db']=10*np.log10(g.speech_power/g.speech_out);g['speech_attenuated_pct']=100*g.speech_attenuated/g.speech_frames;g['onset_attenuated_pct']=100*g.onset_attenuated/g.onset_frames;g.to_csv(ROOT/f'{prefix}_{fn}.csv',index=False)
if __name__=='__main__':
 summarize(evaluate(sorted((ROOT/'previous').glob('*.npz'))),'dpdf_extended')
