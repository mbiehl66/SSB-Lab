from run import *
import run as base
if __name__=='__main__':
 old=pd.read_csv(O/'observations.csv'); done={(r.recording,str(int(r.speaker)),int(r.snr)) for r in old[old.type=='mix'].itertuples()};tasks=[('mix',n,s,v) for n in ['LiveAudio_2026-11-15_15-01-25_AF(1).wav','Solar noise 1a.mp4'] for s in ['1320','5639','7729'] for v in [-10,-5,0] if (n,s,v) not in done];print('remaining',len(tasks),flush=True)
 rows=old.to_dict('records')
 with cf.ProcessPoolExecutor(max_workers=4,initializer=neural.setup) as ex:
  for k,rr in enumerate(ex.map(base.run,tasks),1):
   rows.extend(rr);d=pd.DataFrame(rows);d.to_csv(O/'observations.csv',index=False);d[d.type=='mix'].groupby(['gain_db','path','snr'],as_index=False).mean(numeric_only=True).to_csv(O/'mix_summary.csv',index=False);print(k,len(tasks),rr[0]['recording'],rr[0]['snr'],flush=True)
