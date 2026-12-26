import run_tracking as r
import csv,pathlib,time
from concurrent.futures import ProcessPoolExecutor,as_completed
r.MODES=['track_release']
c=r.corpus()
noise=r.d.bp(r.audio('solar2.mp4'),48000)
jobs=[(kind,sp,uid,ref,x,noise,idx,snr) for idx,(sp,uid,ref,x) in enumerate(c) for kind in ['stationary','retune','drift'] for snr in r.ANCH]
if __name__=='__main__':
 rows=[];start=time.monotonic()
 with ProcessPoolExecutor(max_workers=6,initializer=r.init) as p:
  for f in as_completed([p.submit(r.job,j) for j in jobs]):
   rows.extend(f.result())
   if len(rows)%20==0:print(len(rows),round(time.monotonic()-start),flush=True)
 with (r.P/'results'/'release_counts.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(sorted(rows,key=lambda a:(a['condition'],a['speaker'],a['snr'])))
