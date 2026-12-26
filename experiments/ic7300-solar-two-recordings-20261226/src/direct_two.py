"""Measure detector events on the two original recordings without added speech."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[k]='1'
import csv, json, pathlib
import numpy as np
import tracking as tr, phase_detector as pd
from validate_two import read_noise,ROOT
out=ROOT/'results';out.mkdir(exist_ok=True)
records=[]
for source,x in read_noise().items():
    for detector,scan in [('old',tr.scans(x)),('independent',pd.scans(x,1))]:
        for mode in ['fixed','fast_fade']:
            y,events=tr.process(x,scan,mode)
            records.append(dict(source=source,detector=detector,mode=mode,
                duration_s=len(x)/8000,scans=len(scan),passed=sum(bool(q[2]) for q in scan),
                input_output_rms_db=20*np.log10(np.sqrt(np.mean(x*x))/max(np.sqrt(np.mean(y*y)),1e-20)),
                events=json.dumps(events)))
with (out/'direct.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
for row in records: print(row)
