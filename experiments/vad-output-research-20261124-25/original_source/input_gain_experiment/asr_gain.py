from run import *
from audit_asr import init as asr_init,decode
from asr_pilot import score
import tarfile,json

def init():neural.setup();asr_init()
def evalmix(a):
 name,sp,snr,ref=a;speech=np.load(R/'rfi_vad_screen'/'speech'/f'{sp}.npy');n=loadnoise(R/name);L=9*FS+len(speech);n=np.tile(n,int(np.ceil(L/len(n)))+1)[:L];s=speech*sw.rms(n[6*FS:6*FS+len(speech)])/sw.rms(speech)*10**(snr/20);x=np.r_[np.zeros(6*FS),s,np.zeros(3*FS)].astype('float32')+n;rows=[]
 for g in G:
  amp=10**(g/20);ys=sw.paths(x*amp);neural.df.reset();z=neural.df.process(np.pad(x*amp,(0,800)),FS);z=z[320:320+len(x)];z=np.pad(z,(0,max(0,len(x)-len(z))));
  for path,y in [('CF70/70',ys[1]),('DPDF',z)]:
   clip=y[6*FS:6*FS+len(speech)]/amp
   # equalize decoded active-clip RMS to common nominal amplitude to isolate DSP effect
   clip=(clip/max(sw.rms(clip),1e-8)*.05).astype('float32');hyp=decode(clip);nw,err,cor=score(ref,hyp);rows.append(dict(recording=name,speaker=sp,snr=snr,gain_db=g,path=path,reference=ref,hypothesis=hyp,words=nw,errors=err,correct=cor))
 return rows
if __name__=='__main__':
 sources=json.loads((R/'rfi_vad_screen/speech_sources.json').read_text());wanted={Path(v).stem for v in sources.values()};refs={}
 with tarfile.open(R/'test-clean.tar.gz','r|gz') as t:
  for m in t:
   if not m.name.endswith('.trans.txt'):continue
   for line in t.extractfile(m).read().decode().splitlines():
    k,txt=line.split(' ',1)
    if k in wanted:refs[k]=txt
   if len(refs)==len(wanted):break
 tasks=[(n,s,-5,refs[Path(v).stem]) for n in ['LiveAudio_2026-11-15_15-01-25_AF(1).wav','Solar noise 1a.mp4'] for s,v in sources.items()];rows=[]
 with cf.ProcessPoolExecutor(max_workers=3,initializer=init) as ex:
  for i,rr in enumerate(ex.map(evalmix,tasks),1):
   rows+=rr;d=pd.DataFrame(rows);d.to_csv(O/'asr_observations.csv',index=False);p=d.groupby(['path','gain_db'],as_index=False)[['words','errors','correct']].sum();p['wer']=100*p.errors/p.words;p['wrr']=100*p.correct/p.words;p.to_csv(O/'asr_summary.csv',index=False);print(i,len(tasks),flush=True)
