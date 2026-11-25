from run import *
@njit
def refine(power,prob,protect,learnth,win,up,delay,cancel,depth,ramp,release):
 L=len(power);g=1.;target=1.;hist=np.zeros(win);i=0;count=0;total=0.;last=-10000;quiet=0;pause=0.;gs=np.ones(L);pg=np.ones(L)
 for j in range(L):
  if prob[j]>=learnth:
   if j-last>25:i=0;count=0;total=0.;hist[:]=0
   last=j;total+=power[j]-hist[i];hist[i]=power[j];i=(i+1)%win;count=min(count+1,win)
   if count>=5:target=10**(max(-12.,min(18.,-14+.691-10*np.log10(max(total/count,1e-20))))/20)
   g+=(target-g)*(1-np.exp(-.02/(up if target>g else .12)))
  quiet=0 if protect[j] else quiet+1
  q=max(0.,(quiet-delay)*.02)
  # Limit short uncertain gaps to 3 dB. Longer sustained gaps cancel stored boost, then add attenuation.
  boost=max(0.,20*np.log10(max(g,1e-10)))
  if ramp:
   wanted=min(3.,boost+depth)*min(1.,q/.2)+(cancel*boost+depth-min(3.,boost+depth))*min(1.,max(0.,q-.8)/1.5)
  else:wanted=(cancel*boost+depth)*min(1.,q/.2)
  pause+=(wanted-pause)*(1-np.exp(-.02/(.012 if wanted<pause else release)));gs[j]=g;pg[j]=10**(-pause/20)
 return gs,pg

def protect(p,th,b,h):
 hits=np.flatnonzero(p>=th);v=np.zeros(len(p)+1,dtype=np.int64);np.add.at(v,np.maximum(0,hits-b),1);np.add.at(v,np.minimum(len(p),hits+h+1),-1);return np.cumsum(v[:-1])>0

def main():
 rows=[]
 for f in sorted(O.glob('frames_*.npz')):
  d=np.load(f);n,co=f.stem.split('_')[1:];co=int(co);p,pr,t,turn,on,bounds=[d[k] for k in ['p','prob','t','turn','on','bounds']]
  for a in [0,1]:
   for learn in ['CF','DPDF','union']:
    q={'CF':pr[0],'DPDF':pr[1],'union':np.maximum(pr[0],pr[1])}[learn];lt=.35 if learn!='DPDF' else .5
    base=dict(noise=n,contrast=co,audio=['CF','DPDF'][a],learn=learn)
    for guard in ['CF','DPDF','union']:
     qg={'CF':pr[0],'DPDF':pr[1],'union':np.maximum(pr[0],pr[1])}[guard]
     for th in [.10,.20,.35]:
      for b in [13,25,50]:
       for h in [10,25]:
        protect_mask=protect(qg,th,b,h)
        for dep in [0,10,20]:
         for cancel in [0.,1.]:
          for ramp in [True,False]:
           g,pg=refine(p[a],q,protect_mask,lt,15,.15,0,cancel,dep,ramp,.12);rows.append(dict(**base,guard=guard,th=th,buffer_ms=b*20,hold_ms=h*20,depth=dep,cancel=cancel,ramp=ramp,**metrics(p[a],t,turn,on,bounds,g,pg)))
  pd.DataFrame(rows).to_csv(O/'refine_observations.csv',index=False);print(f.name,flush=True)
if __name__=='__main__':main()
