import run_asr_pilot as p
import concurrent.futures as cf
if __name__=='__main__':
 with cf.ProcessPoolExecutor(max_workers=2,initializer=p.asr_init) as ex:
  for a in ex.map(p.asr_task,[(s,'solar',-5) for s in ['61','121']]):print(a,flush=True)
