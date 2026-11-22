#!/usr/bin/env python3
"""Measured DeepCW multi-channel response to actual SSB Lab offline conventional suppression stages.
Separate experiment, deliberately NOT deployable low-latency worklet validation.
"""
import argparse,json,sys,time
from pathlib import Path
from collections import defaultdict
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from experiments.cw import two_station_filters as base
from ssb.suppression.cf.broadband_chain import run_chain

PROFILES={
 "raw":{},
 "spectral_025":{"spectral":0.25},
 "spectral_055":{"spectral":0.55},
 "mask_025":{"mask":0.25},
 "mask_055":{"mask":0.55},
 "multi_025":{"multi":0.25},
 "multi_055":{"multi":0.55},
 "spectral_mask_025":{"spectral":0.25,"mask":0.25}
}
ORDER=["spectral","mask","multi"]

def pre(x, profile):
 if profile=="raw":return x
 st=PROFILES[profile]
 return run_chain(x, base.SR, ORDER,
                  {s:s in st for s in ORDER},
                  {s:st.get(s,0) for s in ORDER})

def main():
 p=argparse.ArgumentParser()
 p.add_argument("--seeds",nargs="+",type=int,default=[11,23])
 p.add_argument("--offsets",nargs="+",type=int,default=[25,60,100])
 p.add_argument("--snrs",nargs="+",type=int,default=[-8,0])
 p.add_argument("--profiles",nargs="+",default=list(PROFILES))
 p.add_argument("--out",default="experiments/cw/cw_noise_suppression_results.jsonl")
 a=p.parse_args()
 assert set(a.profiles)<=set(PROFILES)
 path=Path(a.out);path.parent.mkdir(parents=True,exist_ok=True)
 total=len(a.seeds)*len(a.offsets)*len(a.snrs)*len(a.profiles)
 print("METHODOLOGY: actual bundled 48k DeepCW multi; alternating 23 WPM generated Morse; offline SSB Lab conventional broadband chain, NOT live AudioWorklet; paired signal/noise cells. CASES",total,flush=True)
 rows=[]
 n=0
 with path.open("w") as f:
  for seed in a.seeds:
   for offset in a.offsets:
    for snr in a.snrs:
     x,_ = base.make_signal(offset,snr,seed,False)
     for profile in a.profiles:
      n+=1
      t=time.perf_counter()
      y=pre(x,profile)
      filtered_rms=float(np.sqrt(np.mean(y*y)))
      raw_rms=float(np.sqrt(np.mean(x*x)))
      ret=base.decode(y,offset)
      row=dict(seed=seed,offset_hz=offset,snr_db=snr,profile=profile,
               input_rms=raw_rms,filtered_rms=filtered_rms,
               elapsed_s=round(time.perf_counter()-t,2),**ret)
      rows.append(row)
      f.write(json.dumps(row)+"\n");f.flush()
      print(f"{n}/{total} S={seed} OFFSET={offset} SNR={snr} "
            f"PROFILE={profile} CER={row['cer']:.4f} "
            f"stations={row['station_count']} "
            f"opened={row['opened_hz']} t={row['elapsed_s']:.2f}s",flush=True)
 grouped=defaultdict(list)
 for r in rows:
  grouped[(r["offset_hz"],r["snr_db"],r["profile"])].append(r["cer"])
 grouped_rows=[dict(offset_hz=k[0],snr_db=k[1],profile=k[2],mean_cer=round(float(np.mean(vals)),5),n=len(vals))
               for k,vals in sorted(grouped.items())]
 sums=defaultdict(list)
 for r in rows:sums[r["profile"]].append(r["cer"])
 overall={k:round(float(np.mean(v)),5) for k,v in sorted(sums.items())}
 summary={"design":"synthetic, two alternating operators, DeepCW multi; offline STFT prototype, not live worklet",
          "n":len(rows),"profiles":PROFILES,"overall_mean_cer":overall,
          "by_offset_snr":grouped_rows}
 path.with_suffix(".summary.json").write_text(json.dumps(summary,indent=2))
 print("SUMMARY_JSON",json.dumps(summary),flush=True)

if __name__=="__main__":main()
