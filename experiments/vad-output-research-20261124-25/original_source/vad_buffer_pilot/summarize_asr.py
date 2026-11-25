import pathlib,json,re,pandas as pd
ROOT=pathlib.Path(__file__).resolve().parent

def align(ref,hyp):
 a=re.findall(r"[a-z0-9']+",ref.lower());b=re.findall(r"[a-z0-9']+",hyp.lower());p=[(j,0) for j in range(len(b)+1)]
 for i,x in enumerate(a,1):
  q=[(i,0)]
  for j,y in enumerate(b,1):
   e,m=p[j-1];q.append(min((p[j][0]+1,p[j][1]),(q[j-1][0]+1,q[j-1][1]),(e+(x!=y),m-(x==y))))
  p=q
 return p[-1][0],-p[-1][1]
rows=[];complete=[]
for folder,num in [('asr_rows',8),('asr_long_rows',2)]:
 for f in sorted((ROOT/folder).glob('*.json')):
  try:r=json.loads(f.read_text())
  except Exception:continue
  if len(r)!=num:continue
  for a in r:
   e,m=align(a['ref'],a['hyp']);assert e==a['errors'];a['correct']=m
  rows.extend(r);complete.append((folder,f.name))
d=pd.DataFrame(rows);d.to_csv(ROOT/'asr_observations.csv',index=False)
g=d.groupby(['noise','snr','engine','buffer_ms','depth_db']).agg(words=('words','sum'),errors=('errors','sum'),correct=('correct','sum'),speakers=('speaker','nunique'),passages=('speaker','size')).reset_index();g['wer']=100*g.errors/g.words;g['wrr']=100*g.correct/g.words;g.to_csv(ROOT/'asr_summary.csv',index=False);print(g.query('speakers==2').round(2).to_string(index=False));print('complete records',len(rows),'mixture sets',len(complete))
