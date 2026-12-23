import os
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1';os.environ['MKL_NUM_THREADS']='1'
import sys,pathlib,re,json,tarfile,hashlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent.parent/'furnace_stability'))
from mixed import *
ROOT=pathlib.Path(__file__).resolve().parent
from concurrent.futures import ProcessPoolExecutor
from faster_whisper import WhisperModel
ARMS=[('off',0,0),('original',1,8),('12k_8ms',4,8),('12k_16ms',4,16),('12k_32ms',4,32)]
def counts(ref,hyp):
 a=re.findall(r"[a-z0-9']+",ref.lower());b=re.findall(r"[a-z0-9']+",hyp.lower());prev=[(0,0,j) for j in range(len(b)+1)]
 for i,aa in enumerate(a,1):
  row=[(0,i,0)]
  for j,bb in enumerate(b,1):
   q=prev[j-1];sub=(q[0]+(aa!=bb),q[1],q[2]);q=prev[j];dele=(q[0],q[1]+1,q[2]);q=row[j-1];ins=(q[0],q[1],q[2]+1);row.append(min([sub,dele,ins],key=sum))
  prev=row
 S,D,I=prev[-1];return len(a),len(a)-S-D,S,D,I
def init():
 global model
 model=WhisperModel(os.environ.get('WHISPER_MODEL','/tmp/furnace_model'),device='cpu',compute_type='int8',cpu_threads=1,num_workers=1)
def recognize(job):
 meta,y=job;seg,_=model.transcribe(s.resample_poly(y,1,3).astype('float32'),beam_size=2,temperature=0,condition_on_previous_text=False,vad_filter=False,language='en');hyp=' '.join(z.text.strip() for z in seg);N,H,S,D,I=counts(meta['reference'],hyp);result=dict(meta,hypothesis=hyp,N=N,H=H,S=S,D=D,I=I)
 p=ROOT/'cases'/f"{meta['utterance']}_{meta['snr']}_{meta['method']}.json";tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(result));tmp.replace(p);return result
def main():
 (ROOT/'cases').mkdir(exist_ok=True)
 x=noise();clips=select();wanted={uid for sp,uid,a in clips};refs={}
 with tarfile.open(ROOT.parent/'test-clean.tar.gz','r:gz') as tar:
  for member in tar:
   if not member.name.endswith('.trans.txt'):continue
   for line in tar.extractfile(member).read().decode().splitlines():
    uid,ref=line.split(' ',1)
    if uid in wanted:refs[uid]=ref
   if len(refs)==len(wanted):break
 assert len(refs)==len(wanted)
 prior=pd.read_csv(ROOT.parent/'furnace_stability'/'mixed_acoustic.csv').set_index(['utterance','snr','factor','hop_ms'])
 def jobs():
  for sp,uid,a in clips:
   lead=3*FS;tail=FS;st0=np.pad(a,(lead,tail));v=x[-len(st0):];sl=slice(lead,lead+len(a))
   for snr in [-10,-5,0,5,10]:
    b0=v*rms(a)/rms(v[sl])*10**(-snr/20);m=st0+b0;m*=min(1,.95/np.max(abs(m)));inp=hashlib.sha256(m.astype('<f4').tobytes()).hexdigest()
    for name,fac,ms in ARMS:
     p=ROOT/'cases'/f'{uid}_{snr}_{name}.json'
     if p.exists():continue
     if fac==0:y=m
     else:
      q=settings(m,fac,ms);y=notch_run(m,*q,48*ms,FS)
     out=hashlib.sha256(y.astype('<f4').tobytes()).hexdigest()
     if fac:
      rec=prior.loc[(uid,snr,fac,ms)];assert rec.input_sha256==inp and rec.output_sha256==out,(uid,snr,name,inp,out,rec.input_sha256,rec.output_sha256)
     yield dict(speaker=sp,utterance=uid,snr=snr,method=name,reference=refs[uid],input_sha256=inp,output_sha256=out),y[sl].astype('float32')
 with ProcessPoolExecutor(max_workers=4,initializer=init) as pool:
  from collections import deque
  pending=deque();it=iter(jobs());n=0
  for _ in range(8):
   j=next(it,None)
   if j is not None:pending.append(pool.submit(recognize,j))
  while pending:
   result=pending.popleft().result();n+=1
   if n%5==0:print('completed',n,result['utterance'],result['snr'],flush=True)
   j=next(it,None)
   if j is not None:pending.append(pool.submit(recognize,j))
 print('complete',len(list((ROOT/'cases').glob('*.json'))),flush=True)
if __name__=='__main__':main()
