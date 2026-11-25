"""Fixed-gap, aligned dry-fallback screen; not a real-time server benchmark."""
import argparse,json,hashlib
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import screen as s
s.NOISE=s.ROOT/'noise'
def run(task):
    noise,snr=task; clip='1284-1180-0003'; path=s.ROOT/'guard_results'/f'{noise}_{snr}.json'
    if path.exists(): return str(path)
    d=s.backend(); z,x,pre,ref,att=s.mixture(d,clip,noise,snr)
    sha=hashlib.sha256(z.tobytes()).hexdigest(); prior=json.loads((s.ROOT/'distributed'/f'{clip}_{noise}_{snr}.json').read_text()); assert sha==prior['mixture_sha256'], (noise,snr,sha,prior['mixture_sha256'])
    H=s.H; LAG=s.LAG; start=pre+s.FS; d.reset(); prefix=s.run_frames(d,z[:start]); state=s.snapshot(d); base=np.concatenate([prefix,s.run_frames(d,z[start:])]); avail=np.ones(len(z),bool); mix_base=s.mix_output(z,base,avail); scored=slice(pre+LAG,pre+LAG+len(x)); assert len(mix_base[scored])==len(x)
    row=dict(noise=noise,snr=snr,clip=clip,sha=sha,cutoff_s=pre/s.FS,baseline=prior['baseline'],variants=[])
    for window in (80,120):
        omit=list(range(2,window//10,3));s.restore(d,state);wet=np.zeros_like(base);wet[:start]=prefix
        for j,k in enumerate(range(start,len(z),H)):
            if j not in omit:wet[k:k+H]=d.process(z[k:k+H])
        for guard in (20,40,60):
            a=avail.copy()
            for j in omit:a[start+j*H:start+(j+1)*H+guard*48]=False
            unsafe=avail.copy()
            for j in omit:unsafe[start+j*H:start+(j+1)*H+((LAG+H-1)//H)*H]=False
            mixed=s.mix_output(z,wet,a);sc=s.asr(ref,mixed[scored]);old=next(v for v in prior['variants'] if v['window_ms']==window and v['stride']==3 and v['policy']=='distributed')
            row['variants'].append(dict(window_ms=window,guard_ms=guard,omitted_indices=omit,unavailable_ms=np.count_nonzero(~a)/48,nominal_pre_gap_history_exposed_ms=np.count_nonzero(a & ~unsafe)/48,scored_relative_rms=float(np.linalg.norm(mixed[scored]-mix_base[scored])/np.linalg.norm(mix_base[scored])),peak=float(np.max(abs(mixed[scored]))),score=sc,prior60_score_matches=(sc==old['score']) if guard==60 else None))
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(row,indent=2)+'\n');tmp.replace(path);return str(path)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=3);p.add_argument('--snr',nargs='+',type=int,default=list(s.WEIGHTS));a=p.parse_args();(s.ROOT/'guard_results').mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        for v in ex.map(run,[(n,k) for k in a.snr for n in ('gaussian','furnace','solar')]):print(v,flush=True)
