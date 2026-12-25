import pathlib,json
import numpy as np
import validate as v
P=pathlib.Path
src=P('project_sources')
out=P('expanded/gate-mixtures');out.mkdir(exist_ok=True)
f=[v.decode(next(src.glob('*13-Furnace*')))]
s=[v.decode(next(src.glob('*15-Solar*')))]
speakers=v.select(src,4)
manifest=[]
for i,sp in enumerate(speakers):
 for cond in ['furnace','solar','mixed','gaussian']:
  for snr in [-5,0]:
   x,sl,_=v.mix(sp,i,cond,snr,f,s)
   name=f'{i}_{cond}_{snr}.f32';x.tofile(out/name)
   manifest.append(dict(file=name,condition=cond,snr=snr,start=sl.start,stop=sl.stop))
(out/'manifest.json').write_text(json.dumps(manifest))
