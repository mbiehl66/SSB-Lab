"""Score full matched-condition transcript results by WRR, WER, DR; no incomplete grid weighted scores."""
from pathlib import Path
from collections import defaultdict
import sys,csv,json,re
import numpy as np
from rapidfuzz.distance import Levenshtein
WEIGHTS={-10:.05,-5:.325,0:.325,5:.20,10:.10}
CASES=['raw','contest_baseline','contest_10ms','normal_baseline','normal_10ms']

def words(s):return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?",s.lower())

def score(root):
    root=Path(root); rows=[]
    manifest=json.loads((root/'manifest.json').read_text()); speakers={x['id'] for x in manifest['speakers']}
    for p in sorted(root.glob('*-*-*_*_*.json')):
        data=json.loads(p.read_text());assert len(data)==5 and {r['case'] for r in data}==set(CASES)
        assert len({r['mixture_sha256'] for r in data})==1
        for r in data:
            a,b=words(r['reference']),words(r['hypothesis']);ops=Levenshtein.editops(a,b)
            s=sum(o.tag=='replace' for o in ops);d=sum(o.tag=='delete' for o in ops);i=sum(o.tag=='insert' for o in ops)
            assert s+d+i==r['errors'] and len(a)==r['words'];rows.append(dict(**r,S=s,D=d,I=i,WRR=100*(len(a)-s-d)/len(a),WER=100*(s+d+i)/len(a),DR=100*d/len(a)))
    with (root/'scored.csv').open('w') as f:
        if rows:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    out={}; metrics=['WRR','WER','DR'];rng=np.random.default_rng(20261124)
    for noise in ['gaussian','furnace','solar','all']:
        dat=[r for r in rows if noise=='all' or r['noise']==noise];types={'gaussian','furnace','solar'} if noise=='all' else {noise}
        complete={snr: all({(r['id'],r['noise']) for r in dat if r['snr']==snr and r['case']==case}=={(s,t) for s in speakers for t in types} for case in CASES) for snr in WEIGHTS}
        def agg(rs):
            n=sum(r['words'] for r in rs);s=sum(r['S'] for r in rs);d=sum(r['D'] for r in rs);i=sum(r['I'] for r in rs)
            return dict(N=n,S=s,D=d,I=i,WRR=100*(n-s-d)/n,WER=100*(s+d+i)/n,DR=100*d/n)
        per={str(snr):{c:agg([r for r in dat if r['snr']==snr and r['case']==c]) for c in CASES} for snr in WEIGHTS if complete[snr]}
        entry=dict(complete_snrs=[s for s in WEIGHTS if complete[s]],per_snr=per,weighted=None,paired_bootstrap=None)
        if all(complete.values()):
            entry['weighted']={c:{m:sum(w*per[str(s)][c][m] for s,w in WEIGHTS.items()) for m in metrics} for c in CASES}
            # Same speaker resample at every noise/SNR, preserve all paired conditions.
            ids=sorted(speakers); draws=rng.multinomial(len(ids),[1/len(ids)]*len(ids),20000)
            boot={}
            for c in CASES:
                scores=np.zeros(len(draws))
                for snr,w in WEIGHTS.items():
                    nr=np.array([sum(r['words'] for r in dat if r['id']==speaker and r['snr']==snr and r['case']==c) for speaker in ids]);cr=np.array([sum(r['words']-r['S']-r['D'] for r in dat if r['id']==speaker and r['snr']==snr and r['case']==c) for speaker in ids]);scores+=w*100*(draws@cr)/(draws@nr)
                boot[c]=scores
            entry['paired_bootstrap']={mode:dict(delta_pp=entry['weighted'][mode+'_10ms']['WRR']-entry['weighted'][mode+'_baseline']['WRR'],ci95_pp=np.percentile(boot[mode+'_10ms']-boot[mode+'_baseline'],[2.5,97.5]).tolist()) for mode in ['contest','normal']}
        out[noise]=entry
    result=dict(weights=WEIGHTS,matched_conditions=len(rows)//5,transcriptions=len(rows),speakers=len(speakers),results=out)
    (root/'weighted_summary.json').write_text(json.dumps(result,indent=2)+'\n');return result
if __name__=='__main__':
    result=score(sys.argv[1]); print('Completed',result['matched_conditions'],'of 120 conditions');
    for n,r in result['results'].items():print(n,r['complete_snrs'],r['weighted'],r['paired_bootstrap'])
