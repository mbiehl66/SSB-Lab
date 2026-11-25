import sys,glob,subprocess
from pathlib import Path
sys.path.insert(0,'/mnt/data/rfi_vad_screen')
import sweep as sw
import numpy as np,pandas as pd
from scipy.ndimage import maximum_filter1d
R=Path(__file__).resolve().parent
files=sorted(glob.glob('/mnt/data/*mp4')+glob.glob('/mnt/data/LiveAudio*.wav'))
levels=[]
for f in files:
 raw=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',f,'-map','0:a:0','-f','f32le','-']),dtype='<f4');db=lambda a:20*np.log10(max(float(a),1e-15));g=85/65
 levels.append(dict(file=Path(f).name,rms_dbfs=db(np.sqrt(np.mean(raw.astype(float)**2))),peak_dbfs=db(np.max(abs(raw))),p999_dbfs=db(np.quantile(abs(raw),.999)),estimated_85_peak_dbfs=db(np.max(abs(raw))*g),fraction_over_full_scale_85=np.mean(abs(raw*g)>=1)))
pd.DataFrame(levels).to_csv(R/'recording_levels.csv',index=False)
sw.P=[(0,0),(70,70)];sw.init();rows=[];gains=[1,85/65];fs=sw.FS
for f in files:
 n=sw.bp(np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',f,'-ac','1','-ar',str(fs),'-f','f32le','-']),dtype='<f4'))
 for sp in sorted((sw.R/'speech').glob('*.npy')):
  speech=np.load(sp)
  for snr in [-10,-5,0]:
   L=9*fs+len(speech);noise=np.tile(np.r_[n,n[::-1]],int(np.ceil(L/(2*len(n)))))[:L];x=speech*sw.rms(noise[6*fs:6*fs+len(speech)])/sw.rms(speech)*10**(snr/20);clean=np.r_[np.zeros(6*fs),x,np.zeros(3*fs)].astype('float32');mix=clean+noise
   frame=np.lib.stride_tricks.sliding_window_view(clean,sw.W)[::sw.H];lev=np.sqrt(np.mean(frame**2,axis=1));lab=lev>=lev.max()*10**(-35/20);t=(np.arange(len(lab))*sw.H+sw.W)/fs;quiet=((t>=3)&(t<5.9))|(t>=6+len(x)/fs+.5)
   for g in gains:
    y=sw.paths(mix*g);p=sw.prob(y);hold=maximum_filter1d(p,25,axis=1,origin=12,mode='nearest');h=maximum_filter1d(hold,46,axis=1,origin=-23,mode='nearest')
    for j,path in enumerate(['Raw','CF 70/70']):
     hit=hold[j]>=.35;z=np.where(h[j]>=.35,1.,10**(-.5));last=1.;gg=[]
     for k in z:last+=(k-last)*(1-np.exp(-.02/(.012 if k>last else .2)));gg.append(last)
     gg=np.array(gg);power=np.mean(np.lib.stride_tricks.sliding_window_view(y[j],sw.H)[sw.W-sw.H::sw.H]**2,axis=1)[:len(lab)];rows.append(dict(recording=Path(f).name,speaker=sp.stem,snr=snr,setting=65 if g==1 else 85,path=path,recall=100*np.mean(hit[lab]),fpr=100*np.mean(hit[quiet]),extra_db=10*np.log10(np.sum(power[quiet])/max(np.sum((power*gg**2)[quiet]),1e-20)),speech_affected=100*np.mean(gg[lab]<10**(-3/20)),mean_probability_speech=np.mean(p[j,lab]),mean_probability_quiet=np.mean(p[j,quiet]),mixture_peak_dbfs=db(np.max(abs(mix*g)))))
 pd.DataFrame(rows).to_csv(R/'vad_observations.csv',index=False);print('done',Path(f).name,flush=True)
df=pd.DataFrame(rows);s=df.groupby(['snr','path','setting']).mean(numeric_only=True);s.to_csv(R/'vad_summary.csv');print(s.round(2).to_string())
