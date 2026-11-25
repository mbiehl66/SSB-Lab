from pathlib import Path
import os,sys,subprocess,concurrent.futures as cf
for k in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS']:os.environ[k]='1'
R=Path('/mnt/data');O=Path(__file__).parent;sys.path.insert(0,str(R/'rfi_vad_screen'));import sweep as sw, neural
import numpy as np,pandas as pd,soundfile as sf,scipy.signal as sg
from scipy.ndimage import maximum_filter1d
from sklearn.metrics import roc_auc_score,roc_curve
FS=8000;H=160;W=256;G=[0,3,6,9];sw.P=[(0,0),(70,70)]
def db(p):return 10*np.log10(max(float(p),1e-20))
def power(x):return np.mean(np.lib.stride_tricks.sliding_window_view(x,H)[W-H::H]**2,axis=1)
def ctrl(p,th):
 h=maximum_filter1d(p,25,origin=12,mode='nearest');f=maximum_filter1d(h,46,origin=-23,mode='nearest');a=1.;out=[]
 for v in f:
  z=1. if v>=th else 10**(-.5);a+=(z-a)*(1-np.exp(-.02/(.012 if z>a else .2)));out.append(a)
 return h,np.array(out)
def loadnoise(f):return sw.bp(np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(f),'-ac','1','-ar','8000','-f','f32le','-']),dtype='<f4'))
def run(a):
 typ,name,sp,snr=a;rows=[]
 if typ=='real':
  x,sr=sf.read(R/name,dtype='float32');x=sw.bp(sg.resample_poly(x,1,2));lab=quiet=on=None
 else:
  speech=np.load(R/'rfi_vad_screen'/'speech'/f'{sp}.npy');n=loadnoise(R/name);L=9*FS+len(speech);n=np.tile(n,int(np.ceil(L/len(n)))+1)[:L];s=speech*sw.rms(n[6*FS:6*FS+len(speech)])/sw.rms(speech)*10**(snr/20);clean=np.r_[np.zeros(6*FS),s,np.zeros(3*FS)].astype('float32');x=clean+n;lev=np.sqrt(np.mean(np.lib.stride_tricks.sliding_window_view(clean,W)[::H]**2,axis=1));lab=lev>=lev.max()*10**(-35/20);t=(np.arange(len(lab))*H+W)/FS;quiet=((t>=3)&(t<5.9))|(t>=6+len(s)/FS+.5);on=lab&(t<t[lab][0]+.2)
 for g in G:
  amp=10**(g/20);ys=sw.paths(x*amp)
  if typ=='mix':
   neural.df.reset();z=neural.df.process(np.pad(x*amp,(0,800)),FS);z=z[320:320+len(x)];z=np.pad(z,(0,max(0,len(x)-len(z))));ys=np.vstack([ys,z])
  ps=sw.prob(ys);pow0=power(ys[0]);
  for j,path in enumerate(['Raw','CF70/70','DPDF'][:len(ys)]):
   p=ps[j];pw=power(ys[j])[:len(p)];th=.5 if j==2 else .35;h,z=ctrl(p,th);hit=h>=th
   row=dict(type=typ,recording=name,speaker=sp,snr=snr,gain_db=g,path=path,input_peak_dbfs=20*np.log10(np.max(abs(x*amp))),input_over_full_scale_pct=100*np.mean(abs(x*amp)>=1),output_rms_dbfs=db(np.mean(pw)),output_gain_compensated_rms_dbfs=db(np.mean(pw))-g,detected_pct=100*hit.mean(),mean_p=p.mean(),controller_atten_db=db(np.mean(pw)/np.mean(pw*z*z)))
   if typ=='mix':
    l=lab[:len(p)];q=quiet[:len(p)];o=on[:len(p)];v=l|q;fpr,tpr,_=roc_curve(l[v],h[v]);row.update(recall=100*hit[l].mean(),fpr=100*hit[q].mean(),auc=roc_auc_score(l[v],h[v]),recall_at_5fpr=100*max(tpr[fpr<=.05]),noise_reduction_db=db(np.sum(pow0[:len(p)][q])/np.sum(pw[q])),extra_pause_db=db(np.sum(pw[q])/np.sum((pw*z*z)[q])),speech_affected_pct=100*np.mean(z[l]<10**(-3/20)),onset_affected_pct=100*np.mean(z[o]<10**(-3/20)),final_pause_gaincomp_dbfs=db(np.mean((pw*z*z)[q]))-g)
   rows.append(row)
 return rows
if __name__=='__main__':
 tasks=[('real',p.name,'',None) for p in sorted(R.glob('* AF.wav')) if not p.name.startswith('LiveAudio')];tasks += [('mix',n,s,v) for n in ['LiveAudio_2026-11-15_15-01-25_AF(1).wav','Solar noise 1a.mp4'] for s in ['1320','5639','7729'] for v in [-10,-5,0]]
 rows=[]
 with cf.ProcessPoolExecutor(max_workers=4,initializer=neural.setup) as ex:
  for k,rr in enumerate(ex.map(run,tasks),1):
   rows.extend(rr);df=pd.DataFrame(rows);df.to_csv(O/'observations.csv',index=False);df[df.type=='real'].to_csv(O/'real_summary.csv',index=False)
   if (df.type=='mix').any():df[df.type=='mix'].groupby(['gain_db','path','snr'],as_index=False).mean(numeric_only=True).to_csv(O/'mix_summary.csv',index=False)
   print(k,len(tasks),rr[0]['recording'],rr[0]['snr'],flush=True)
