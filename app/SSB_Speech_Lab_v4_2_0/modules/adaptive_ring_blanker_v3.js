'use strict';
// Experimental 48-kHz causal ringing-template enhancement around BurstBlankerV2.
// The template is learned ONLY from previously detected impulses in this signal.
// No generator-provided waveform, labels, or test metadata are used.
// 12 ms reduced lookahead; no additional delay. Fixed-size ring buffers.
// BurstBlankerV2 is defined by the preceding module in the worklet bundle.
class AdaptiveRingBlankerV3 {
 constructor(fs=48000, opts={}){
  if(fs!==48000)throw new RangeError('Research prototype validated at 48 kHz only');
  this.fs=fs;this.delay=Math.round(fs*((opts.lookaheadMs??12)/1000));this.mask=8191;
  this.inner=new BurstBlankerV2(fs,opts);
  this.lead=32;this.tail=260;this.len=this.lead+this.tail;
  this.template=new Float64Array(this.len);this.candidate=new Float64Array(this.len);
  this.templateCount=0;this.templatePower=0;this.ready=false;
  this.pending=new Int32Array(16);this.nPending=0;
  this.correction=new Float64Array(8192);this.correctionTags=new Int32Array(8192);this.correctionTags.fill(-1);
  this.bestPos=-1;this.bestR=0;this.bestAmp=0;this.matchR=0;this.matchAmp=0;this.lastRepair=-999999;
  this.repairStart=new Int32Array(64);this.repairEnd=new Int32Array(64);this.repairCount=0;
  this.detected=0;this.learnRejected=0;this.learned=0;this.templateRejected=0;
  this.tune={minTemplateEvents:opts.minTemplateEvents??3, minSimilarity:opts.minSimilarity??.75, minPeak:opts.minPeak??.035, minRelative:opts.minRelative??1.4, ringGain:opts.ringGain??1, maxTemplates:opts.maxTemplates??12};
  const callback=this.inner.repair.bind(this.inner);
  this.inner.repair=(a,b,which)=>{callback(a,b,which);if(which==='short'){const j=this.repairCount++&63;this.repairStart[j]=a;this.repairEnd[j]=b;if(this.nPending<this.pending.length)this.pending[this.nPending++]=a+this.inner.pre;}};
 }
 observe(t,n){
  // Event template needs samples 0.67ms before and 5.42ms after the local peak.
  if(t<64||t>n-300)return false;
  const buf=this.inner.input,M=this.mask;
  let p=t-8,largest=0;
  for(let k=t-8;k<t+48;k++){const a=Math.abs(buf[k&M]);if(a>largest){largest=a;p=k;}}
  if(p<this.lead||p+this.tail>=n||largest<.025)return true;
  let s0=0,s1=0;
  for(let k=0;k<22;k++)s0+=buf[(p-this.lead+k)&M];
  for(let k=0;k<30;k++)s1+=buf[(p+this.tail-30+k)&M];
  s0/=22;s1/=30;
  const amp=buf[p&M]-(s0*(this.len-1-this.lead)+s1*this.lead)/(this.len-1);
  if(Math.abs(amp)<.025)return true;
  let corr=0,a2=0,b2=0,tailE=0,mainE=0;
  for(let k=0;k<this.len;k++){
   const bias=s0+(s1-s0)*k/(this.len-1);
   const v=(buf[(p-this.lead+k)&M]-bias)/amp;
   this.candidate[k]=v;
   if(k>=this.lead+24&&k<this.lead+120)tailE+=v*v;
   if(k>=this.lead&&k<this.lead+24)mainE+=v*v;
   if(k<this.lead+144){corr+=v*this.template[k];a2+=v*v;b2+=this.template[k]*this.template[k];}
  }
  if(this.templateCount===0){this.template.set(this.candidate);this.templateCount=1;return true;}
  const sim=corr/(Math.sqrt(a2*b2)+1e-12);
  if(sim<.71){this.learnRejected++;return true;}
  const weight=1/Math.min(this.tune.maxTemplates,this.templateCount+1);
  for(let k=0;k<this.len;k++)this.template[k]+=(this.candidate[k]-this.template[k])*weight;
  this.templateCount++;
  if(this.templateCount>=this.tune.minTemplateEvents){
   let ta=0,ma=0,tEnergy=0;
   for(let k=this.lead;k<this.lead+24;k++)ma+=this.template[k]**2;
   for(let k=this.lead+24;k<this.lead+120;k++)ta+=this.template[k]**2;
   if(ta/(ma+1e-12)>=.055){
    // Raised-cosine taper prevents discontinuities in predicted subtraction.
    for(let k=0;k<16;k++)this.template[k]*=Math.sin(.5*Math.PI*k/16)**2;
    for(let k=0;k<50;k++)this.template[this.len-50+k]*=Math.cos(.5*Math.PI*k/50)**2;
    this.ready=true;this.learned++;
   }
  }
  // Once ready, freeze template. Avoid changing its taper or waveform on later events.
  return true;
 }
 matchAt(p){
  let dot=0,x2=0,mean2=0;
  const M=this.mask,base=p-this.lead;
  for(let k=0;k<this.len;k++){
   const x=this.inner.input[(base+k)&M], t=this.template[k];
   dot+=x*t;x2+=x*x;
  }
  const r=Math.abs(dot)/Math.sqrt((x2+1e-12)*(this.templatePower+1e-12));
  const amp=dot/this.templatePower;
  // Same past-only reference across candidates: no clean reference or oracle SNR.
  let rms=0;const prior=p-360;
  for(let k=0;k<1440;k+=4){const s=this.inner.input[(prior-k)&M];rms+=s*s;}
  rms=Math.sqrt(rms/360);
  if(r>=this.tune.minSimilarity && Math.abs(amp)>Math.max(this.tune.minPeak,this.tune.minRelative*rms)){this.matchR=r;this.matchAmp=amp;return true;}
  return false;
 }
 apply(p,amp){
  const a=p-this.lead,M=this.mask;
  for(let k=0;k<this.len;k++){
   const idx=a+k,slot=idx&M;
   // Multiple close impulses are uncommon: sums are supported within same ring slot.
   if(this.correctionTags[slot]!==idx){this.correctionTags[slot]=idx;this.correction[slot]=0;}
   let protection=1;
   // v2 already interpolated the high-energy impulse head. Do not subtract
   // another copy there: correct only the surviving ringing tail.
   for(let j=0;j<Math.min(this.repairCount,64);j++){
    const a0=this.repairStart[j],b0=this.repairEnd[j];
    if(idx>=a0-18 && idx<=b0+18){
     if(idx>=a0&&idx<=b0){protection=0;break;}
     protection=Math.min(protection,idx<a0?(a0-idx)/18:(idx-b0)/18);
    }
   }
   this.correction[slot]-=this.tune.ringGain*protection*amp*this.template[k];
   // Override interpolating v2 repairs only for this high-confidence matched waveform.
  }
  this.detected++;this.lastRepair=p;
 }
 tick(x){
  const y=this.inner.tick(x);const n=this.inner.time-1;
  // Enroll only past v2 high-confidence short-pulse detections. Training uses
  // no future event beyond the fixed 16ms delay.
  for(let i=0;i<this.nPending;){
   if(n-this.pending[i]<310){i++;continue;}
   const wasReady=this.ready;
   if(!wasReady)this.observe(this.pending[i],n);
   this.pending[i]=this.pending[--this.nPending];
  }
  if(this.ready&&this.templatePower===0){
   for(let k=0;k<this.len;k++)this.templatePower+=this.template[k]**2;
  }
  if(this.ready && n%2===0){
   const p=n-this.tail-1; // template right edge is in the past at current sample
   if(p>this.lead && p-this.lastRepair>140){
    const match=this.matchAt(p);
    if(match){
     if(this.bestPos<0||this.matchR>this.bestR){this.bestPos=p;this.bestR=this.matchR;this.bestAmp=this.matchAmp;}
    }
    if(this.bestPos>=0 && p-this.bestPos>160){
     this.apply(this.bestPos,this.bestAmp);this.bestPos=-1;this.bestR=0;
    }
   }
  }
  const z=n-this.delay; if(z>=0 && this.correctionTags[z&this.mask]===z){
   return y+this.correction[z&this.mask];
  }
  return y;
 }
}
// AudioWorklet class exposed to shared receiver front end.
