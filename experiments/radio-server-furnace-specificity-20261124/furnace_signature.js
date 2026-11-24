'use strict';
/* Experimental furnace-specific acquisition gate around the existing tracker.
 * Requires the server's 4096-point spectrum at an 8 ms cadence. It does not
 * delay audio. It can reject real interference that lacks persistent drifting
 * spectral regions; it cannot identify the physical source of a signal.
 */
const FurnaceCombTracker=require('./furnace_comb.js');
class FurnaceSignatureTracker {
 constructor(){this.base=new FurnaceCombTracker();this.reset();}
 reset(){this.avg=null;this.count=0;this.hits=0;this.last=[];this.history=[];this.motion=[];this.confirm=0;this.base.reset();}
 update(db,hz,low,high){
  if(Math.abs(hz-48000/4096)>1e-6)throw Error('Selective furnace requires 4096-point spectrum');
  const result=this.base.update(db,hz,Math.max(800,low),high);
  const tau=.5,alpha=1-Math.exp(-.008/tau);
  if(!this.avg)this.avg=Array.from(db);else for(let k=0;k<db.length;k++)this.avg[k]+=alpha*(db[k]-this.avg[k]);
  this.count++;
  const a=this.avg,sm=a.map((v,k)=>(a[Math.max(0,k-2)]+4*a[Math.max(0,k-1)]+6*v+4*a[Math.min(a.length-1,k+1)]+a[Math.min(a.length-1,k+2)])/16);
  const bands=[],radius=10;
  for(let k=Math.max(radius,Math.ceil(Math.max(800,low)/hz));k<=Math.min(sm.length-radius-1,Math.floor(high/hz));k++){
   if(sm[k]<=sm[k-1]||sm[k]<sm[k+1])continue;
   const ref=sm.slice(k-radius,k+radius+1).sort((a,b)=>a-b)[radius],height=sm[k]-ref;
   if(height<5||sm[k]<-100)continue;
   bands.push(k*hz);
  }
  const stable=bands.filter(f=>this.last.some(q=>Math.abs(q-f)<=35));this.last=bands;
  const good=stable.length>=3&&Math.max(...stable)-Math.min(...stable)>=900;
  this.hits=good?this.hits+1:0;
  // Motion over 96 ms, in the persistent regions only. This is a heuristic
  // for drift, not proof that peaks are the same physical spectral line.
  const cur=result.notches.filter(n=>n.depth>=.7&&stable.some(f=>Math.abs(n.freq-f)<=75)).map(n=>n.freq);
  const prev=this.history.length>=12?this.history[this.history.length-12]:[];
  const shifts=cur.map(f=>prev.length?Math.min(...prev.map(g=>Math.abs(g-f))):0).sort((a,b)=>a-b);
  const moved=cur.length>=3&&prev.length>=3&&shifts[Math.floor(shifts.length/2)]>=6;
  this.history.push(cur);if(this.history.length>12)this.history.shift();
  this.motion.push(moved);if(this.motion.length>25)this.motion.shift();
  const motionOK=this.motion.length>=25&&this.motion.filter(Boolean).length>=12;
  this.confirm=good&&motionOK?this.confirm+1:0;
  const active=this.count>=Math.ceil(tau/.008)&&this.hits>=25&&this.confirm>=40;
  const notches=active?result.notches.filter(n=>stable.some(f=>Math.abs(n.freq-f)<=75)):[];
  return {notches,lines:notches.length,mode:active?'detecting':'learning',status:active?'Furnace signature verified':'Waiting for furnace signature',bands:stable};
 }
}
module.exports=FurnaceSignatureTracker;
