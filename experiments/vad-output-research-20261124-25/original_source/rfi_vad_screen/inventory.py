from pathlib import Path
import subprocess,numpy as np,pandas as pd,scipy.signal as s
R=Path(__file__).resolve().parent; FS=8000
sos=s.butter(4,[250,2950],btype='bandpass',fs=FS,output='sos')
def bp(x):return s.sosfilt(sos,x).astype('float32')
if __name__=='__main__':
 rows=[];(R/'noise').mkdir(exist_ok=True)
 for i,f in enumerate(sorted(p for p in (R/'input').iterdir() if p.suffix.lower() in ['.mp3','.mp4'])):
  raw=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(f),'-vn','-ac','1','-ar','8000','-f','f32le','-']),dtype='<f4');x=bp(raw);np.save(R/'noise'/f'{i:02}.npy',x);freq,p=s.welch(x,FS,nperseg=min(4096,len(x)));v=p[(freq>=250)&(freq<=2950)]+1e-18;share=np.sort(v)[-max(1,int(.02*len(v))):].sum()/v.sum();flat=np.exp(np.log(v).mean())/v.mean();e=np.mean(x[:len(x)//160*160].reshape(-1,160)**2,axis=1);db=10*np.log10(e+1e-15);spread=np.percentile(db,90)-np.percentile(db,10);crest=20*np.log10((np.max(abs(x))+1e-12)/(np.sqrt(np.mean(x*x))+1e-12));ef,ep=s.periodogram(np.sqrt(e)-np.sqrt(e).mean(),fs=50);ei=(ef>=.5)&(ef<=24);typ='line-dominated' if share>.5 else ('impulsive / variable' if crest>17 or spread>12 else 'broadband / mixed');rows.append(dict(id=i,file=f.name,seconds=len(x)/FS,band_fraction=np.sum(x*x)/max(np.sum(raw*raw),1e-15),flatness=flat,top2pct_power=share,crest_dB=crest,frame_spread_dB=spread,env_peak_Hz=ef[ei][np.argmax(ep[ei])],env_peak_fraction=ep[ei].max()/max(ep[ei].sum(),1e-18),screen_class=typ,repeat_needed=len(x)<14*FS))
 df=pd.DataFrame(rows);df.to_csv(R/'inventory.csv',index=False);print(df[['id','file','seconds','screen_class','top2pct_power','crest_dB']].round(2).to_string(index=False));print(df.screen_class.value_counts())
