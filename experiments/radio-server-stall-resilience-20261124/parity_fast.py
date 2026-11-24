import json,subprocess
import numpy as np
from ssb.radio_server.jitter import AdaptivePlayback
rng=np.random.default_rng(20261124)
for contest in (True,False):
 for rate in (44100,48000):
  for fast in (False,True):
   p=AdaptivePlayback(contest,fast);events=[];output=[];seq=0
   initial=rng.uniform(-.1,.1,2400 if contest else 4800).astype('float32');events.append(dict(push=initial.tolist(),seq=seq,gap=False));p.push(seq,initial);seq+=1
   for i in range(2000):
    if i%2==0 and i not in (400,402,900):
     if i in (404,902):seq+=2 if i==404 else 1
     x=rng.uniform(-.1,.1,256).astype('float32');events.append(dict(push=x.tolist(),seq=seq,gap=False));p.push(seq,x);seq+=1
    events.append(dict(render=128));output.extend(p.render(128,rate))
   js=json.loads(subprocess.check_output(['node','parity_fast.js'],input=json.dumps(dict(rate=rate,contest=contest,fast=fast,events=events)).encode()));a=np.asarray(output,dtype='float32');b=np.asarray(js['y'],dtype='float32');assert np.array_equal(a,b),(contest,rate,fast,np.max(abs(a-b)))
   for k,v in p.state().items():assert abs(v-js['state'][k])<1e-8,(k,v,js['state'][k])
   print(contest,rate,fast,len(a),'exact')
