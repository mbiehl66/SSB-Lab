from pathlib import Path
import shutil
base=Path('currentapp')
helper="""
function limitCombinedCombDepth(items,fs){
 const comb=items.filter(n=>n.kind==='solar'||n.kind==='furnace');
 if(!comb.some(n=>n.kind==='solar')||!comb.some(n=>n.kind==='furnace'))return items;
 const limitDb=LIMIT_DB;
 const ceiling=Math.pow(10,-limitDb/10);
 const coeff=comb.map(n=>{
  const f=Number(n.freq),w=2*Math.PI*f/fs;
  return {c:Math.cos(w),a:Math.sin(w)*Math.max(2,Math.min(800,Number(n.width)||8))/(2*f),
    d:Math.max(0,Math.min(1,Number(n.depth??1)))};
 });
 const rows=[];
 for(const n of comb)for(const offset of [-.5,0,.5]){
  const f=Math.max(0,Math.min(fs*.45,Number(n.freq)+offset*(Number(n.width)||8)));
  const w=2*Math.PI*f/fs,c=Math.cos(w),sn=Math.sin(w),row=new Float64Array(coeff.length);
  for(let i=0;i<coeff.length;i++){
   const z=coeff[i],delta=c-z.c,q=z.a*sn,den=delta*delta+q*q;
   row[i]=den>1e-24?q*q/den:0;
  }
  rows.push(row);
 }
 function safe(scale){
  for(const row of rows){
   let power=1;
   for(let i=0;i<row.length;i++){
    const d=coeff[i].d*scale;
    power*=1-(2*d-d*d)*row[i];
    if(power<ceiling)return false;
   }
  }
  return true;
 }
 if(safe(1))return items;
 let lo=0,hi=1;
 for(let i=0;i<12;i++){const m=(lo+hi)/2;if(safe(m))lo=m;else hi=m;}
 let i=0;
 return items.map(n=>(n.kind==='solar'||n.kind==='furnace')?{...n,depth:coeff[i++].d*lo}:n);
}
"""
for limit in [18,24]:
 dest=Path('candidate'+str(limit))
 if dest.exists():shutil.rmtree(dest)
 shutil.copytree(base,dest)
 p=dest/'ssb/interface/interface.html';t=p.read_text()
 a=t.index('function applyCombNotches(){');b=t.index('function syncFurnaceTimer(){',a)
 orig=t[a:b].replace('autoNotches=mergeCombNotches(list);','''const now=(live.ctx?.currentTime||0)*1000;
 if(solarOn&&furnaceOn){
  const last=live.lastJointCombTime??-Infinity;
  if(now>=last&&now-last<40)return autoNotches;
  live.lastJointCombTime=now;
 }else live.lastJointCombTime=-Infinity;
 autoNotches=limitCombinedCombDepth(mergeCombNotches(list),live.ctx?.sampleRate||48000);''')
 t=t[:a]+orig+helper.replace('LIMIT_DB',str(limit))+t[b:];p.write_text(t)
