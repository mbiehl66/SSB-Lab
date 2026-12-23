from order_study import *
# Source-only acoustic stress test (unverified labels, mixed voice not a noise-only test).
files={'solar1':P/'12-Solar-noise-1a.mp4','solar2':P/'15-Solar-noise-2a.mp4','furnace2':P/'14-Furnace-noise-2a.mp4','furnace_new':next(IN.glob('*AF furnace.wav')),'regular_new':next(IN.glob('*AF noise.wav')),'real_mixed_voice':next(IN.glob('*solar furnace voice.wav'))}
z={k:load(v) for k,v in files.items()}
N=FS*10;t=np.arange(N)/FS;f=1373.;carrier=np.sin(2*np.pi*f*t);carrier/=rms(carrier)
def src(k,offset):
 x=clip_noise(z[k],N,offset);return x/rms(x)
cases={'solar1':src('solar1',FS*3),'solar2':src('solar2',0),'furnace_new':src('furnace_new',FS*20),'regular_new':src('regular_new',FS*5),'real_mixed_voice':src('real_mixed_voice',FS*10),'solar2_furnace_new_carrier':src('solar2',0)+src('furnace_new',FS*20)+.35*src('regular_new',FS*5)+.75*carrier,'regular_carrier':src('regular_new',FS*5)+.75*carrier}
arms=['off','F','S','A','FS','SF']+[''.join(v) for v in permutations('FSA')]+['parallel48','parallel_uncapped']
rows=[]
for name,x in cases.items():
 x=x*.05/rms(x);p=slice(3*FS,None);dets={};cache={'':(x,[])}
 def stage(seq):
  if seq in cache:return cache[seq]
  prev,stats=stage(seq[:-1]);k=seq[-1];q=detect_for(prev,k)
  if len(seq)==1:dets[k]=q
  y,m=filter_bank(prev,{k:q});cache[seq]=(y,stats+[m]);return cache[seq]
 for method in arms:
  if method.startswith('parallel'):
   for k in 'FSA':stage(k)
   y,stats=filter_bank(x,dets,1 if method=='parallel48' else 2);stats=[stats]
  else:y,stats=stage('' if method=='off' else method)
  # Coherent 1373-Hz amplitude, excludes acquisition period.
  zz=np.exp(-2j*np.pi*f*t[p]);att=20*np.log10((abs(x[p]@zz)+1e-12)/(abs(y[p]@zz)+1e-12))
  rows.append(dict(condition=name,method=method,level_reduction_db=20*np.log10(rms(x[p])/rms(y[p])),carrier_attenuation_db=att if 'carrier' in name else None,mean_A=sum(v['mean_A'] for v in stats),mean_F=sum(v['mean_F'] for v in stats),mean_S=sum(v['mean_S'] for v in stats),max_requested=max([v['max_requested'] for v in stats],default=0),peak_states=max([v['peak_states'] for v in stats],default=0)))
 pd.DataFrame(rows).to_csv(ROOT/'live_diagnostics.csv',index=False);print(name,'complete',flush=True)
