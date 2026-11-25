from replay import *
import sys
# Candidates specified from development before evaluating holdout.
profiles=[('previous',1000,200,800,20,3),('union0.2',700,100,300,20,0),('union0.2+df-65',700,100,300,20,0),('corrob0.2_df-65',700,100,300,20,0),('df-65',700,100,300,20,0),('corrob0.2_df-55',700,200,300,20,3),('union0.2+df-65',300,100,300,20,3)]
cols=['rule','pre','hold','confirm','depth','cap']
rows=[]
for f in sorted((O/'holdout').glob('frames_*.npz')):
 a=pd.DataFrame(evaluate(f));# evaluate() original grid, does not include 700 ms; use same evaluator with timing grid instead
 from refine_timing import evaluate as ev2
 b=pd.DataFrame(ev2(f));a=pd.concat([a,b]).drop_duplicates(subset=cols)
 for profile in profiles:
  q=a[(a[cols]==list(profile)).all(axis=1)];assert len(q)==1,(profile,len(q));rows.append(q)
 print(f.name,flush=True)
 d=pd.concat(rows);d.to_csv(O/'validation_observations.csv',index=False)
d.groupby(cols,as_index=False).mean(numeric_only=True).to_csv(O/'validation_summary.csv',index=False)
