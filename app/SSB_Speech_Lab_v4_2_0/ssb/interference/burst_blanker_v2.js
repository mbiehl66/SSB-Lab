'use strict';
/* Experimental dual-lane burst blanker. 48 kHz mono, 12 ms fixed latency.
 * Lane A retains a conservative single-sample transient detector for short pulses
 * and band-limited ringing. Lane B detects out-of-band broadband bursts from
 * 0.33-ms HF energy against a delayed 15-45 ms running energy floor.
 * Each lane repairs only validated short-lived intervals. No allocations in tick().
 */
class BurstBlankerV2 {
 constructor(fs=48000, opts={}) {
  this.smoothLong=opts.smoothLong??false;this.fs=fs;this.delay=Math.round(fs*((opts.lookaheadMs??12)/1000));this.mask=8191;
  this.input=new Float32Array(8192);this.output=new Float32Array(8192);
  this.hpSq=new Float64Array(8192);this.time=0;
  this.window=Math.round(.012*fs);this.half=Math.floor(this.window/2);this.sumSq=0;
  this.threshold=opts.threshold??5;this.floor=opts.floor??.035;
  this.shortGap=Math.round(fs*.001);this.pre=Math.round(fs*(opts.shortPre??.00042));this.post=Math.round(fs*(opts.shortPost??.001));this.shortMax=Math.round(fs*(opts.shortMax??.006));
  this.first=-1;this.last=-1;
  this.hpX=new Float64Array(4);this.hpY=new Float64Array(4);this.hpAlpha=1/(1+2*Math.PI*5100/fs);
  this.hfShort=Math.round(fs*.0006);this.hfLagA=Math.round(fs*.014);this.hfLagB=Math.round(fs*.044);
  this.hfNow=0;this.hfOld=0;
  this.hfThreshold=opts.hfThreshold??3.0;this.hfFloor=opts.hfFloor??.007;this.hfRelease=opts.hfRelease??2.1;
  this.hfFirst=-1;this.hfLast=-1;this.hfGap=Math.round(fs*((opts.hfPost??.00045)+.0002));this.hfPre=Math.round(fs*(opts.hfPre??.0003));this.hfPost=Math.round(fs*(opts.hfPost??.00045));
  this.hfMax=Math.round(fs*.0145);this.detected=0;this.rejected=0;this.repairedSamples=0;this.shortEvents=0;this.longEvents=0;
 }
 repair(a,b,which){
  if(a<1)return;const old=this.input[(a-1)&this.mask],next=this.input[(b+1)&this.mask];
  if(b>=this.time-1)return;
  const end=Math.max(1,b-a+2);for(let k=a;k<=b;k++){
   const t=(k-a+1)/end;const f=which==='long'&&this.smoothLong?t*t*(3-2*t):t;
   this.output[k&this.mask]=old+(next-old)*f;
  }
  this.detected++;this.repairedSamples+=b-a+1;
  if(which==='long')this.longEvents++;else this.shortEvents++;
 }
 closeShort(){if(this.first<0)return;
  const a=Math.max(1,this.first-this.pre),b=this.last+this.post;
  if(b-a<=this.shortMax)this.repair(a,b,'short');else this.rejected++;
  this.first=-1;
 }
 closeLong(){if(this.hfFirst<0)return;
  const a=Math.max(1,this.hfFirst-this.hfPre),b=this.hfLast+this.hfPost;
  if(b-a<=this.hfMax && b-a>=Math.round(this.fs*.0017))this.repair(a,b,'long');else this.rejected++;
  this.hfFirst=-1;
 }
 tick(x){
  const n=this.time++;
  if(n>=this.window){const old=this.input[(n-this.window)&this.mask];this.sumSq-=old*old;}
  this.sumSq+=x*x;
  this.input[n&this.mask]=x;this.output[n&this.mask]=x;
  // High-pass energy at frequencies above the usual SSB speech passband.
  let hp=x;for(let st=0;st<4;st++){const y=this.hpAlpha*(this.hpY[st]+hp-this.hpX[st]);this.hpX[st]=hp;this.hpY[st]=y;hp=y;}const power=hp*hp;this.hpSq[n&this.mask]=power;
  this.hfNow+=power;if(n>=this.hfShort)this.hfNow-=this.hpSq[(n-this.hfShort)&this.mask];
  if(n>=this.hfLagA)this.hfOld+=this.hpSq[(n-this.hfLagA)&this.mask];
  if(n>=this.hfLagB)this.hfOld-=this.hpSq[(n-this.hfLagB)&this.mask];
  if(n>this.hfLagB){
   const rms=Math.sqrt(Math.max(0,this.hfNow)/this.hfShort);
   const old=Math.sqrt(Math.max(0,this.hfOld)/(this.hfLagB-this.hfLagA));
   const t=n-Math.floor(this.hfShort/2);
   const high=rms>Math.max(this.hfFloor,this.hfThreshold*old);
   const low=rms<Math.max(this.hfFloor*.75,this.hfRelease*old);
   if(high){if(this.hfFirst<0)this.hfFirst=t;this.hfLast=t;}
   else if(this.hfFirst>=0){
    if(!low)this.hfLast=t;
    else if(t-this.hfLast>this.hfGap)this.closeLong();
   }
   if(this.hfFirst>=0 && t-this.hfFirst>this.hfMax+this.hfGap){this.rejected++;this.hfFirst=-1;}
  }
  const t=n-this.half;
  if(n>=this.window){
   const mid=this.input[t&this.mask];const rms=Math.sqrt(Math.max(1e-8,this.sumSq/this.window));
   const high=Math.abs(mid)>Math.max(this.floor,this.threshold*rms);
   if(high){if(this.first>=0 && t-this.last>this.shortGap)this.closeShort();if(this.first<0)this.first=t;this.last=t;}
   else if(this.first>=0 && t-this.last>this.shortGap)this.closeShort();
  }
  return n>=this.delay?this.output[(n-this.delay)&this.mask]:0;
 }
}
// AudioWorklet source, class is provided to later stages in this bundle.
