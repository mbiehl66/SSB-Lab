"""Short paired full-chain paced tests. Run without simultaneous benchmarks."""
import argparse
from pathlib import Path
import torch
from bench_receive_tracking import run,prepare

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ['model','vad','furnace','solar1','solar2']:p.add_argument(arg,type=Path)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    torch.set_num_threads(1);x=prepare(a.furnace,a.solar1,a.solar2)['solar2']
    for name,mode,track in [('solar2_baseline','contest',{'solar':True}),('solar2_fast','contest',{'solar':True,'solar_profile':'fast60'}),('solar2_fast_normal','normal',{'solar':True,'solar_profile':'fast60'}),('solar2_fast_both','contest',{'solar':True,'furnace':True,'solar_profile':'fast60'})]:
        r=run(name,mode,x,track,a.model,a.vad,a.out);s=r['scheduler'];m=s['monitor'];print(name,r['first'],r['analysis'],r['processing_p99_ms'],m.get('missingSamples'),s['vad_missed'],flush=True)
if __name__=='__main__':main()
