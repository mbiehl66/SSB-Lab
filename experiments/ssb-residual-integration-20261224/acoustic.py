"""Measure pause level change on the matched, locally rendered pilot files."""
import argparse,csv,pathlib,hashlib
import numpy as np
from pilot import FS,SNRS,WEIGHTS,rms,digest

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",type=pathlib.Path,required=True)
    args=ap.parse_args();root=args.out
    with (root/"counts.csv").open(newline="") as f:counts=list(csv.DictReader(f))
    rows=[]
    for r in counts:
        name=r["utterance"]+"_"+r["snr"]
        x=np.fromfile(root/(name+".f32"),dtype="<f4")
        y=np.fromfile(root/(name+"_"+r["method"]+".f32"),dtype="<f4")
        assert digest(x)==r["input_sha256"] and digest(y)==r["output_sha256"]
        assert len(x)==len(y)
        # The input has a three-second lead and a one-second tail.
        pause=slice(len(x)-3*FS//4,len(x))
        rows.append(dict(utterance=r["utterance"],snr=int(r["snr"]),method=r["method"],
            pause_attenuation_db=float(20*np.log10(rms(x[pause])/rms(y[pause]))),
            input_sha256=r["input_sha256"],output_sha256=r["output_sha256"]))
    def save(name,records):
        with (root/name).open("w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    save("acoustic.csv",rows)
    summary=[]
    for method in sorted(set(r["method"] for r in rows)):
        db=0
        for snr,w in zip(SNRS,WEIGHTS):
            a=[r["pause_attenuation_db"] for r in rows if r["method"]==method and r["snr"]==snr]
            assert len(a)==2
            db+=w*sum(a)/len(a)
        summary.append(dict(method=method,weighted_mean_pause_attenuation_db=db))
    save("acoustic_summary.csv",summary)
    print(summary)
if __name__=="__main__":main()
