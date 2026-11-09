#!/usr/bin/env python3
"""Append-only WRR milestone registry; select by capped weighted WRR, WER tiebreak."""
import argparse, json, pathlib, shutil
p=argparse.ArgumentParser()
p.add_argument('--blocks',type=int,choices=(2,8),required=True)
p.add_argument('--step',type=int,required=True)
p.add_argument('--report',type=pathlib.Path,required=True)
p.add_argument('--onnx',type=pathlib.Path,required=True)
p.add_argument('--checkpoint',type=pathlib.Path,required=True)
p.add_argument('--registry',type=pathlib.Path,required=True)
a=p.parse_args()
r=json.loads(a.report.read_text());primary=r['capped']
if not primary['complete'] or set(primary['by_snr'])!= {'-10','-5','0','5','10'}:
 raise SystemExit('Incomplete validation: refusing checkpoint selection')
if any(primary['by_snr'][s]['speakers']!=8 for s in primary['by_snr']):raise SystemExit('Missing speakers')
wrr=primary['weighted_WRR_pct']
wer=sum({-10:.05,-5:.35,0:.35,5:.2,10:.05}[int(s)]*v['WER_pct'] for s,v in primary['by_snr'].items())
ins=sum(v['I'] for v in primary['by_snr'].values())
a.registry.parent.mkdir(parents=True,exist_ok=True)
rows=json.loads(a.registry.read_text()) if a.registry.exists() else []
row=dict(blocks=a.blocks,step=a.step,weighted_WRR_pct=wrr,weighted_WER_pct=wer,total_insertions=ins,
         onnx=str(a.onnx),checkpoint=str(a.checkpoint),by_snr=primary['by_snr'])
if any(x['step']==a.step for x in rows):raise SystemExit('Milestone already recorded')
rows.append(row)
a.registry.write_text(json.dumps(rows,indent=2))
# Rank in declared priority order: WRR first, WER only if exact WRR tie.
best=sorted(rows,key=lambda v:(-v['weighted_WRR_pct'],v['weighted_WER_pct'],v['total_insertions'],v['step']))[0]
print(json.dumps({'completed_steps':a.step,'WRR_pct':wrr,'WER_pct':wer,'insertions':ins,
 'best_step':best['step'],'best_WRR_pct':best['weighted_WRR_pct'],'best_WER_pct':best['weighted_WER_pct']},indent=2))