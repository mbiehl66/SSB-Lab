from neural import *
from audit_asr import init as asr_init,decode
from scipy.ndimage import maximum_filter1d
import neural
import re

def gate(p):
 h=maximum_filter1d(p,25,origin=12,mode='nearest');f=maximum_filter1d(h,46,origin=-23,mode='nearest');a=np.where(f>=.5,1.,10**(-10/20));g=[];z=1.
 for q in a:z+=(q-z)*(1-np.exp(-.02/(.012 if q>z else .2)));g.append(z)
 return np.array(g)
def textnorm(t):return re.findall(r"[a-z0-9']+",t.lower())
def score(ref,hyp):
 a=textnorm(ref);b=textnorm(hyp);n=len(a);m=len(b);d=np.zeros((n+1,m+1),int);d[:,0]=np.arange(n+1);d[0,:]=np.arange(m+1)
 for i in range(1,n+1):
  for j in range(1,m+1):d[i,j]=min(d[i-1,j]+1,d[i,j-1]+1,d[i-1,j-1]+(a[i-1]!=b[j-1]))
 i,j=n,m;cor=0
 while i or j:
  if i and j and d[i,j]==d[i-1,j-1]+(a[i-1]!=b[j-1]):cor+=a[i-1]==b[j-1];i-=1;j-=1
  elif i and d[i,j]==d[i-1,j]+1:i-=1
  else:j-=1
 return n,int(d[n,m]),cor

def init_asr():neural.setup();asr_init()
def evaluate(args):
 i,s,v,ref=args;clean,x=mix_for(i,s,v);ys=paths(x);n=len(np.load(R/'speech'/f'{s}.npy'));data=np.load(R/'frames'/f'{i:02}_{s}_{v}.npz');d=np.load(R/'df_frames'/f'{i:02}_{s}_{v}.npz');neural.df.reset();y=neural.df.process(np.pad(x,(0,800)),FS)[320:320+len(x)];y=np.pad(y,(0,max(0,len(x)-len(y))));t=data['t']; sample_t=np.arange(len(x))/FS;gcf=np.interp(sample_t,t,gate(data['p'][10]),left=1,right=1);gdf=np.interp(sample_t,t,gate(d['p']),left=1,right=1)
 paths_to_score={'raw':x,'mask70':ys[2],'spectral50':ys[4],'70/70':ys[10],'raw + VAD(70/70)':x*gcf,'DPDF':y,'DPDF + VAD':y*gdf};rows=[]
 for key,z in paths_to_score.items():
  hyp=decode(z[6*FS:6*FS+n].astype('float32'));nw,err,correct=score(ref,hyp);rows.append(dict(id=i,speaker=s,snr=v,path=key,reference=ref,hypothesis=hyp,words=nw,errors=err,correct=correct))
 return rows
if __name__=='__main__':
 import concurrent.futures as cf
 refs={};sources=json.loads((R/'speech_sources.json').read_text());wanted={Path(v).stem for v in sources.values()}
 with tarfile.open(R.parent/'test-clean.tar.gz','r|gz') as t:
  for m in t:
   if not m.name.endswith('.trans.txt'):continue
   for line in t.extractfile(m).read().decode().splitlines():
    k,txt=line.split(' ',1)
    if k in wanted:refs[k]=txt
   if len(refs)==len(wanted):break
 tasks=[(i,s,-5,refs[Path(v).stem]) for i in [0,5,10] for s,v in sources.items()];out=[]
 with cf.ProcessPoolExecutor(max_workers=4,initializer=init_asr) as ex:
  for k,rows in enumerate(ex.map(evaluate,tasks),1):out.extend(rows);pd.DataFrame(out).to_csv(R/'asr_observations.csv',index=False);print('ASR mixture',k,'of',len(tasks),flush=True)
 o=pd.DataFrame(out);a=o.groupby(['id','path'],as_index=False)[['words','errors','correct']].sum();a['wer']=100*a.errors/a.words;a['wrr']=100*a.correct/a.words;a.to_csv(R/'asr_summary.csv',index=False);print(a.to_string(index=False))
