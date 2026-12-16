"""Pool word counts by SNR, apply fixed project weights and paired speaker bootstrap."""
import argparse, json, collections
from pathlib import Path
import numpy as np
WEIGHTS={-10:.1,-5:.325,0:.325,5:.2,10:.05}
def main():
    p=argparse.ArgumentParser();p.add_argument('files',nargs='+');p.add_argument('--out',required=True);args=p.parse_args()
    rows=[json.loads(line) for f in args.files for line in open(f) if line.strip()]
    seen=set()
    for r in rows:
        key=tuple(r[k] for k in ('model','speaker','clip','snr','method'))
        if key in seen: raise ValueError(f'duplicate {key}')
        seen.add(key)
    models=sorted({r['model'] for r in rows}); speakers=sorted({r['speaker'] for r in rows})
    methods=['none','fixed','speech','aligned','combined']
    table={}
    for r in rows:
        k=(r['model'],r['method'],r['snr'],r['speaker'])
        v=table.setdefault(k,np.zeros(4,dtype=np.int64));v+=np.array([r[x] for x in ('N','S','D','I')])
    for m in models:
      for method in methods:
       for snr in WEIGHTS:
        for sp in speakers:
         if (m,method,snr,sp) not in table: raise ValueError(f'missing {(m,method,snr,sp)}')
    def calc(m,method,spks):
        per={}
        for snr in WEIGHTS:
            n,s,d,i=sum((table[m,method,snr,sp] for sp in spks),np.zeros(4,dtype=np.int64))
            per[snr]=dict(N=int(n),S=int(s),D=int(d),I=int(i),WRR=100*(n-s-d)/n)
        return sum(w*per[k]['WRR'] for k,w in WEIGHTS.items()),per
    rng=np.random.default_rng(20261216)
    draws=rng.choice(speakers,size=(5000,len(speakers)),replace=True)
    result={'weights':WEIGHTS,'speakers':speakers,'rows':len(rows),'models':{}}
    for m in models:
        result['models'][m]={}
        for method in methods:
            score,per=calc(m,method,speakers)
            d={}
            for base in ('none','fixed'):
                dif=score-calc(m,base,speakers)[0]
                boots=np.array([calc(m,method,sp)[0]-calc(m,base,sp)[0] for sp in draws])
                d[base]={'delta_pp':float(dif),'paired_speaker_bootstrap_95_pp':np.quantile(boots,[.025,.975]).tolist()}
            result['models'][m][method]={'weighted_WRR':float(score),'by_snr':per,'differences':d}
    Path(args.out).write_text(json.dumps(result,indent=2)+'\n')
    for m in models:
        for method,v in result['models'][m].items():
            print(m,method,round(v['weighted_WRR'],2), 'vs fixed',round(v['differences']['fixed']['delta_pp'],2),v['differences']['fixed']['paired_speaker_bootstrap_95_pp'])
if __name__=='__main__':main()
