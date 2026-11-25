'use strict';
// Guarded raw-AF noise-reference meter; no filtered or VAD feedback.
class StableSnrMeter{
 constructor(){this.reset();}
 reset(){this.frames=[];this.last=null;this.count=0;this.ref=null;this.lastRef=null;this.current={snr:null,state:"learning"};}
 observe(db,hz,low,high,now,rawVadProbability=null){
  if(!Number.isFinite(now)||!(hz>0))return this.current;
  if(this.last!==null&&now-this.last<80&&now>=this.last)return this.current;
  if(this.last!==null&&(now-this.last>250||now<this.last))this.reset();
  this.last=now;
  const lo=Math.max(1,Math.ceil(low/hz)),hi=Math.min(db.length-1,Math.floor(high/hz)),n=hi-lo+1;
  if(n<48){this.reset();return this.current;}
  const groups=new Float64Array(24),width=Math.floor(n/24),extra=n%24;
  let k=lo,total=0;
  for(let g=0;g<24;g++){
   const end=k+width+(g<extra?1:0);
   for(;k<end;k++){const d=db[k];if(Number.isNaN(d)||d===Infinity){this.reset();return this.current;}groups[g]+=d===-Infinity?0:Math.pow(10,d/10);}
   total+=groups[g];
  }
  if(!(total>0)||!Number.isFinite(total)||total/n<1e-12){this.reset();return this.current;}
  this.frames.push({total,groups,now,p:Number.isFinite(rawVadProbability)&&rawVadProbability>=0&&rawVadProbability<=1?rawVadProbability:null});this.count++;
  if(this.frames.length>40)this.frames.shift();
  const meanGroup=rows=>{const a=new Float64Array(24);for(const r of rows)for(let g=0;g<24;g++)a[g]+=r.groups[g]/rows.length;return a;};
  const mean=rows=>rows.reduce((a,r)=>a+r.total,0)/rows.length;
  const longReady=this.frames.length>=40&&now-this.frames[0].now>=3500;
  if(this.ref&&now-this.lastRef>30000){this.ref=null;this.lastRef=null;}
  if(this.count%5===0){
   const candidates=[];
   if(longReady)candidates.push([this.frames.slice(-40),'stable']);
   // Strictly aligned raw-input VAD only, with one second of power
   // evidence and 300 ms preceding probability context. Never use output VAD.
   const context=this.frames.slice(-13);
   if(!this.ref&&this.count>=15&&context.length===13&&now-context[0].now>=1100&&context.every(f=>f.p!==null&&f.p<=.5))
    candidates.push([this.frames.slice(-10),'vad']);
   for(const [rows,kind] of candidates){
    const b=Array.from({length:rows.length/5},(_,i)=>mean(rows.slice(i*5,i*5+5)));
    const mu=b.reduce((a,v)=>a+v,0)/b.length,cv=Math.sqrt(b.reduce((a,v)=>a+(v-mu)**2,0)/b.length)/Math.max(mu,1e-30);
    if(cv>.09||Math.max(...b)/Math.max(Math.min(...b),1e-30)>1.35||(this.ref&&mu>this.ref.power*1.10))continue;
    const candidate=meanGroup(rows);
    if(!this.ref||mu<this.ref.power*.9)this.ref={power:mu,groups:candidate,cv,kind};
    else{this.ref.power=.9*this.ref.power+.1*mu;this.ref.cv=.9*this.ref.cv+.1*cv;this.ref.kind='stable';for(let g=0;g<24;g++)this.ref.groups[g]=.9*this.ref.groups[g]+.1*candidate[g];}
    this.lastRef=now;break;
   }
  }
  if(!this.ref||this.frames.length<20){this.current={snr:null,state:longReady?"unstable reference":"learning"};return this.current;}
  const recent=this.frames.slice(-20),q=mean(recent),ratio=q/this.ref.power,excess=ratio-1,r=meanGroup(recent),scale=10*Math.log10(Math.max(ratio,1e-30));
  let uniform=0;
  for(let g=0;g<24;g++)if(Math.abs(10*Math.log10(Math.max(r[g],1e-25)/Math.max(this.ref.groups[g],1e-25))-scale)<1.5)uniform++;
  if(excess>.50&&uniform>=20){this.ref=null;this.lastRef=null;this.current={snr:null,state:"noise-level change"};return this.current;}
  if(excess<=Math.max(.025,1.25*this.ref.cv)){this.current={snr:null,state:"no reliable speech excess"};return this.current;}
  this.current={snr:Math.max(-20,Math.min(30,10*Math.log10(excess))),state:"estimate",referenceKind:this.ref.kind};return this.current;
 }
}
if(typeof module!=='undefined'&&module.exports)module.exports=StableSnrMeter;
if(typeof window!=='undefined')window.StableSnrMeter=StableSnrMeter;
