"""Aggregate exact case rows; never silently discard missing/faulted arms."""
import csv, json, sys, collections, itertools
from pathlib import Path
ARMS=('raw','cf','dpdf','cf_qso','dpdf_qso','contest_cf','contest_dpdf')
NOISES=('gaussian','furnace','solar'); SNRS=(-10,-5,0,5,10)
WEIGHTS=dict(zip(SNRS,(.05,.325,.325,.2,.1)))
SPK=(1188,1221,1284,1580)
root=Path(sys.argv[1]); out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
rows=[]
for p in sorted(root.rglob('rows.jsonl')):
    rows += [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
keys=collections.defaultdict(list)
for r in rows:keys[r['noise'],r['speaker'],r['snr'],r['arm']].append(r)
expect=set(itertools.product(NOISES,SPK,SNRS,ARMS))
missing=sorted(expect-set(keys)); duplicate=[k for k,v in keys.items() if len(v)!=1]
errors=[r for r in rows if 'error' in r]; unexpected=sorted(set(keys)-expect)
valid=[r for r in rows if 'error' not in r]
for r in valid:assert r['n']==r['correct']+r['s']+r['d'] and all(r[k]>=0 for k in ('correct','s','d','i','n'))
match=[]
for n,sp,snr in itertools.product(NOISES,SPK,SNRS):
    g=[keys[n,sp,snr,a] for a in ARMS]
    if all(len(r)==1 and 'error' not in r[0] for r in g):
        g=[r[0] for r in g];assert len({r['input_sha256'] for r in g})==1 and len({r['reference'] for r in g})==1
        match+=g
qc=dict(expected=len(expect),received=len(rows),valid=len(valid),matched=len(match),missing=missing,duplicate=duplicate,unexpected=unexpected,errors=errors)
qc['qso_fault_cases']=[{k:r[k] for k in ('noise','speaker','snr','arm')} for r in valid if r.get('diag',{}).get('qso_evidence_fault')]
qc['acquisition']={}
for n in ('furnace','solar'):
    for a in ARMS[1:]:
        g=[r for r in valid if r['noise']==n and r['arm']==a];qc['acquisition'][n+'/'+a]=dict(n=len(g),ever=sum(r['diag']['first_active_s'] is not None for r in g),onset=sum(r['diag']['active_at_onset'] for r in g))
(out/'qc.json').write_text(json.dumps(qc,indent=2)+'\n')

def counts(g):
    d={k:sum(r[k] for r in g) for k in ('n','correct','s','d','i')}
    return dict(cases=len(g),**d,WRR=100*d['correct']/d['n'] if d['n'] else None,WER=100*(d['s']+d['d']+d['i'])/d['n'] if d['n'] else None,DR=100*d['d']/d['n'] if d['n'] else None)

def write(name,rows):
    if not rows:return
    with (out/name).open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
# Complete paired blocks only, no accidental denominator differences.
by=[];weighted=[]
for n,a in itertools.product((*NOISES,'all'),ARMS):
    g=[r for r in match if r['arm']==a and (n=='all' or r['noise']==n)]
    cells=[]
    for snr in SNRS:
        c=counts([r for r in g if r['snr']==snr]);cells.append(c);by.append(dict(noise=n,arm=a,snr=snr,weight=WEIGHTS[snr],**c))
    if all(c['n'] for c in cells):
        weighted.append(dict(noise=n,arm=a,cases=len(g),n=sum(c['n'] for c in cells),**{'weighted_'+k:sum(WEIGHTS[s]*c[k] for s,c in zip(SNRS,cells)) for k in ('WRR','WER','DR')}))
write('by_snr.csv',by);write('weighted.csv',weighted)
print(json.dumps({k:v for k,v in qc.items() if k not in ('errors','missing','duplicate','unexpected','qso_fault_cases','acquisition')},indent=2));print('Weighted results:',weighted)
