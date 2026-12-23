"""Reduced matched WRR pilot with direct short-context Whisper encoder, max 64 tokens."""
from order_study import *
from faster_whisper import WhisperModel
from faster_whisper.tokenizer import Tokenizer
import io
from concurrent.futures import ProcessPoolExecutor,as_completed
def init_fast():
 global model,tok,prompt
 model=WhisperModel(os.environ['WHISPER_MODEL'],device='cpu',compute_type='int8',cpu_threads=2,num_workers=1)
 tok=Tokenizer(model.hf_tokenizer,model.model.is_multilingual,task='transcribe',language='en');prompt=model.get_prompt(tok,[],without_timestamps=True)
def pilot_job(j):
 meta,x,st,sl,pa,arms=j;cache={'':(x,[])};dets={}
 def stage(seq):
  if seq in cache:return cache[seq]
  prev,stats=stage(seq[:-1]);k=seq[-1];q=detect_for(prev,k)
  if len(seq)==1:dets[k]=q
  y,m=filter_bank(prev,{k:q});cache[seq]=(y,stats+[m]);return cache[seq]
 for method in arms:
  if method.startswith('parallel'):
   for k in 'FSA':stage(k)
   y,m=filter_bank(x,dets,1 if method=='parallel48' else 2);stats=[m]
  else:y,stats=stage('' if method=='off' else method)
  p=ROOT/'pilot_cases'/f"{meta['condition']}_{meta['utterance']}_{meta['snr']}_{method}.json"
  if p.exists():continue
  wav=s.resample_poly(y[sl],1,3).astype('float32');features=model.feature_extractor(wav,padding=0)
  enc=model.encode(features)
  result=model.model.generate(enc,[prompt],beam_size=2,max_length=64,suppress_blank=True,suppress_tokens=[-1],return_no_speech_prob=True)[0]
  hyp=tok.decode(result.sequences_ids[0]).strip();N,H,S,D,I=counts(meta['reference'],hyp)
  r=dict(meta,method=method,input_sha256=digest(x),output_sha256=digest(y),N=N,H=H,S=S,D=D,I=I,hypothesis=hyp,no_speech_prob=result.no_speech_prob,pause_att_db=20*np.log10(rms(x[pa])/rms(y[pa])),max_requested=max([v['max_requested'] for v in stats],default=0),peak_states=max([v['peak_states'] for v in stats],default=0))
  for k in ['mean_A','mean_S','mean_F']:r[k]=sum(v[k] for v in stats)
  p.write_text(json.dumps(r));print('scored',p.name,H,N,flush=True)
 return meta['condition'],meta['utterance'],meta['snr']
def inputs():
 prior=pd.read_csv(ROOT/'furnace_wrr'/'counts.csv').drop_duplicates('utterance').set_index('utterance')
 wanted=['1320-122617-0003','1995-1836-0001'];audio={}
 with tarfile.open(P/'06-test-clean.tar.gz','r|gz') as tar:
  for m in tar:
   if m.name.endswith('.flac') and pathlib.Path(m.name).stem in wanted:
    uid=pathlib.Path(m.name).stem;a,sr=sf.read(io.BytesIO(tar.extractfile(m).read()));a=bp(s.resample_poly(a,FS//sr,1));audio[uid]=a*.05/rms(a)
    if len(audio)==len(wanted):break
 assert len(audio)==2
 f=load(next(IN.glob('*AF furnace.wav')));so=load(P/'15-Solar-noise-2a.mp4');r=load(next(IN.glob('*AF noise.wav')))
 arms=['off','F','S','A','FS','SF']+[''.join(z) for z in permutations('FSA')]+['parallel48','parallel_uncapped']
 # First score all anchors of the key condition; regular-noise negative control afterwards.
 for cond,methods in [('new_mixed_carrier',arms),('regular_only',['off','A','FSA','SFA','parallel48','parallel_uncapped']),('new_mixed_no_carrier',['off','FS','SF','FSA','SFA','parallel_uncapped'])]:
  for snr in SNRS:
   for uid,a in audio.items():
    sp=int(uid.split('-')[0]);st=np.pad(a,(LEAD,FS));sl=slice(LEAD,LEAD+len(a));pa=slice(LEAD+len(a)+FS//4,None)
    def norm(z):
     z=clip_noise(z,len(st),sp*2311);return z/rms(z[sl])
    z=norm(r) if cond=='regular_only' else norm(f)+norm(so)+.35*norm(r)
    if cond=='new_mixed_carrier':
     c=np.sin(2*np.pi*1373*np.arange(len(st))/FS);z+=.75*c/rms(c[sl])
    x=st+z*rms(a)/rms(z[sl])*10**(-snr/20);x*=min(1,.95/np.max(abs(x)))
    yield dict(condition=cond,utterance=uid,speaker=sp,snr=snr,reference=prior.loc[uid,'reference'],carrier_hz=1373 if cond=='new_mixed_carrier' else 0),x,st,sl,pa,methods
def summarize_pilot():
 d=pd.DataFrame([json.loads(p.read_text()) for p in sorted((ROOT/'pilot_cases').glob('*.json'))])
 assert (d.H+d.S+d.D==d.N).all();assert d.groupby(['condition','utterance','snr']).input_sha256.nunique().eq(1).all()
 d.to_csv(ROOT/'pilot_counts.csv',index=False);g=d.groupby(['condition','method','snr'])[['N','H','S','D','I']].sum();g['WRR']=100*g.H/g.N;g['IR']=100*g.I/g.N;g.to_csv(ROOT/'pilot_per_snr.csv')
 rows=[]
 for (cond,method),a in d.groupby(['condition','method']):
  b=g.loc[(cond,method)].reindex(SNRS);r=dict(condition=cond,method=method,cases=len(a),WRR=float(b.WRR@WTS) if len(a)==10 else np.nan,IR=float(b.IR@WTS) if len(a)==10 else np.nan,max_requested=a.max_requested.max(),peak_states=a.peak_states.max())
  for k in ['pause_att_db','mean_A','mean_F','mean_S']:r[k]=float(a.groupby('snr')[k].mean().reindex(SNRS)@WTS) if len(a)==10 else np.nan
  rows.append(r)
 pd.DataFrame(rows).to_csv(ROOT/'pilot_summary.csv',index=False)
if __name__=='__main__':
 (ROOT/'pilot_cases').mkdir(exist_ok=True);print('compiling',flush=True)
 x=np.ones(4800)*.01;detect_for(x,'F');filter_bank(x,{'A':(EMPTY,2400,2)},1)
 print('compiled',flush=True);jobs=list(inputs());print('jobs',len(jobs),flush=True)
 with ProcessPoolExecutor(max_workers=3,initializer=init_fast) as pool:
  futures=[pool.submit(pilot_job,j) for j in jobs]
  for i,f in enumerate(as_completed(futures),1):
   print('case finished',i,f.result(),flush=True);summarize_pilot()
 summarize_pilot()
