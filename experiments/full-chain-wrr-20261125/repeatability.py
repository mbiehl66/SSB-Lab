"""Compare repeated enhanced arms from initial and corrected CI runs."""
import pathlib,json,csv,sys,statistics
p=pathlib.Path(sys.argv[1]);key=lambda r:(r['noise'],r['speaker'],r['snr'],r['arm']);weights={-10:.05,-5:.325,0:.325,5:.2,10:.1}
def load(d):return {key(r):r for f in (p/d).glob('*/rows.jsonl') for r in map(json.loads,f.read_text().splitlines()) if 'error' not in r}
a=load('initial');b=load('corrected');k=sorted(set(a)&set(b));assert all(a[x]['input_sha256']==b[x]['input_sha256'] and a[x]['n']==b[x]['n'] for x in k)
rows=[]
for n in ('gaussian','furnace','solar','all'):
 for arm in ('cf','dpdf','cf_qso','dpdf_qso','contest_cf','contest_dpdf'):
  xs=[x for x in k if x[-1]==arm and (n=='all' or x[0]==n)]
  if not xs:continue
  def score(m):return sum(w*100*sum(m[x]['correct'] for x in xs if x[2]==s)/sum(m[x]['n'] for x in xs if x[2]==s) for s,w in weights.items())
  wa,wb=score(a),score(b)
  rows.append(dict(noise=n,arm=arm,n_cases=len(xs),same_input_hash=len(xs),same_correct=sum(a[x]['correct']==b[x]['correct'] for x in xs),same_text=sum(a[x]['hypothesis']==b[x]['hypothesis'] for x in xs),max_abs_rms_difference_db=max(abs(a[x]['diag']['score_rms_dbfs']-b[x]['diag']['score_rms_dbfs']) for x in xs),initial_weighted_WRR=wa,corrected_weighted_WRR=wb,delta_pp=wb-wa))
with (p/'summary/repeatability.csv').open('w') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
print('Repeated cases',len(k),'same count',sum(a[x]['correct']==b[x]['correct'] for x in k),'same text',sum(a[x]['hypothesis']==b[x]['hypothesis'] for x in k),'max rms diff',max(abs(a[x]['diag']['score_rms_dbfs']-b[x]['diag']['score_rms_dbfs']) for x in k))
for r in rows:
 if r['noise']=='all':print(r)
