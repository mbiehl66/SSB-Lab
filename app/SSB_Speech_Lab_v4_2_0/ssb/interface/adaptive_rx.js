'use strict';
// Experimental receive policy. Manual engine choice is an invariant.
function selectProfile(engine,noise,band,impulse=false){
  const cf=engine==="conventional";
  const rows={
    furnace:{unknown:[0,0,.50],weak:[0,0,.70],mid:[0,0,.50],strong:[0,0,.30],veryStrong:[0,0,0]},
    diffuse:{unknown:[0,.25,0],weak:[0,.70,0],mid:[0,.50,0],strong:[0,.25,0],veryStrong:[0,0,0]},
    solar:{unknown:[.02,.18,.28],weak:[.10,.25,.50],mid:[.06,.22,.39],strong:[.02,.18,.28],veryStrong:[0,0,0]},
    unknown:{unknown:[.02,.18,.28],weak:[.06,.22,.39],mid:[.04,.20,.34],strong:[.02,.18,.28],veryStrong:[0,0,0]}
  };
  const [multi,mask,spectral]=rows[noise==="mixed"?"furnace":noise][band];
  const furnace=cf&&(noise==="furnace"||noise==="mixed");
  const solar=noise==="solar"||noise==="mixed";
  const strength=cf?{multi,mask,spectral}:{multi:0,mask:0,spectral:0};
  // No claim that these interpolated choices optimize the production model.
  const wet=band==="veryStrong"?.80:band==="strong"?.90:.95;
  return {engine,noise,band,furnace,solar,impulse:!!impulse,notch:.70,
    cf:strength,wet,gate:false,vad:{mode:"cnn_gru",attack_ms:40,hold_ms:120,release_ms:300,threshold:.50}};
}

class FurnaceAcquisition {
  constructor(baseTracker){this.base=baseTracker;this.reset();}
  reset(){this.base.reset();this.avg=null;this.count=0;this.hits=0;this.last=[];this.history=[];this.motion=[];this.confirm=0;this.lastEvidence=-Infinity;this.latched=false;}
  update(db,hz,low,high){
    // Exact validated scan geometry; do not apply the experimental gate at another rate.
    if(Math.abs(hz-48000/4096)>1e-6){this.reset();return {active:false,notches:[]};}
    db=Array.from(db.slice(0,512),v=>Number.isFinite(v)?Math.max(-160,v):-160);
    const result=this.base.update(db,hz,Math.max(800,low),high);
    const alpha=1-Math.exp(-.008/.5);
    if(!this.avg)this.avg=db.slice();else for(let k=0;k<db.length;k++)this.avg[k]+=alpha*(db[k]-this.avg[k]);
    this.count++;
    const a=this.avg,sm=a.map((v,k)=>(a[Math.max(0,k-2)]+4*a[Math.max(0,k-1)]+6*v+4*a[Math.min(a.length-1,k+1)]+a[Math.min(a.length-1,k+2)])/16);
    const bands=[],r=10;
    for(let k=Math.max(r,Math.ceil(Math.max(800,low)/hz));k<=Math.min(sm.length-r-1,Math.floor(high/hz));k++){
      if(sm[k]<=sm[k-1]||sm[k]<sm[k+1])continue;
      const ref=sm.slice(k-r,k+r+1).sort((x,y)=>x-y)[r];
      if(sm[k]-ref>=5&&sm[k]>=-100)bands.push(k*hz);
    }
    const stable=bands.filter(f=>this.last.some(q=>Math.abs(q-f)<=35));this.last=bands;
    const good=stable.length>=3&&Math.max(...stable)-Math.min(...stable)>=900;
    this.hits=good?this.hits+1:0;
    const cur=result.notches.filter(n=>n.depth>=.7&&stable.some(f=>Math.abs(n.freq-f)<=75)).map(n=>n.freq);
    const prev=this.history.length>=12?this.history[this.history.length-12]:[];
    const shifts=cur.map(f=>prev.length?Math.min(...prev.map(g=>Math.abs(g-f))):0).sort((x,y)=>x-y);
    const moved=cur.length>=3&&prev.length>=3&&shifts[Math.floor(shifts.length/2)]>=6;
    this.history.push(cur);if(this.history.length>12)this.history.shift();
    this.motion.push(moved);if(this.motion.length>25)this.motion.shift();
    const motionOK=this.motion.length>=25&&this.motion.filter(Boolean).length>=12;
    this.confirm=good&&motionOK?this.confirm+1:0;
    const ready=this.count>=63&&this.hits>=25&&this.confirm>=40;
    if(ready){this.latched=true;this.lastEvidence=this.count;}
    else if(this.latched&&good&&motionOK)this.lastEvidence=this.count;
    if(this.count-this.lastEvidence>250)this.latched=false;
    return {active:this.latched,notches:this.latched?result.notches:[],regions:stable.length};
  }
}

class InputNoiseEstimator {
  constructor(){this.reset();}
  reset(){this.frames=[];this.last=-Infinity;this.current={snr:null,diffuse:false};}
  observe(db,hz,low,high,now){
    if(now-this.last<80)return this.current||{snr:null,diffuse:false};
    this.last=now;
    const lo=Math.max(1,Math.ceil(low/hz)),hi=Math.min(db.length-1,Math.floor(high/hz));
    if(hi-lo<48){this.reset();return {snr:null,diffuse:false};}
    const groups=new Float64Array(24),counts=new Uint32Array(24);
    for(let k=lo;k<=hi;k++){
      if(!Number.isFinite(db[k]))continue;
      const g=Math.min(23,Math.floor(24*(k-lo)/(hi-lo+1)));
      groups[g]+=Math.pow(10,db[k]/10);counts[g]++;
    }
    if(counts.some(n=>!n)){this.current={snr:null,diffuse:false};return this.current;}
    const powers=Array.from(groups,(p,i)=>p/counts[i]);
    const total=groups.reduce((a,b)=>a+b,0);
    if(!Number.isFinite(total)||total/(hi-lo+1)<1e-10){this.reset();return {snr:null,diffuse:false};}
    this.frames.push({now,total,powers});
    this.frames=this.frames.filter(f=>now-f.now<=10000).slice(-130);
    if(this.frames.length<40||now-this.frames[0].now<3900){this.current={snr:null,diffuse:false};return this.current;}
    // Quietest 20% of raw AF frames: a provisional temporal noise reference.
    // Unlike the output meter this never observes the result of its own filters.
    const sorted=this.frames.slice().sort((a,b)=>a.total-b.total);
    const quiet=sorted.slice(0,Math.max(8,Math.floor(sorted.length*.2)));
    const nf=quiet.reduce((s,f)=>s+f.total,0)/quiet.length;
    const mean=Array.from({length:24},(_,i)=>quiet.reduce((s,f)=>s+f.powers[i],0)/quiet.length);
    const avg=mean.reduce((a,b)=>a+b,0)/24;
    const flat=Math.exp(mean.reduce((a,b)=>a+Math.log(Math.max(b,1e-30)),0)/24)/Math.max(avg,1e-30);
    const recent=this.frames.filter(f=>now-f.now<=2500).map(f=>f.total).sort((a,b)=>a-b);
    const q=recent[Math.floor(.8*(recent.length-1))];
    const ratio=q/Math.max(nf,1e-30);
    const quietSpan=quiet.at(-1).total/Math.max(quiet[0].total,1e-30);
    // An absence of measurable signal variation is not a measured very-low SNR.
    // Require recurrent quiet evidence and a finite speech-excess estimate.
    const snr=ratio>1.08&&quietSpan<3?Math.max(-15,Math.min(25,10*Math.log10(ratio-1))):null;
    this.current={snr,diffuse:flat>.72&&quietSpan<3,flatness:flat};return this.current;
  }
}

function impulseEvidence(samples){
  if(!samples||samples.length<128)return false;
  const abs=Array.from(samples,x=>Math.abs(x)).filter(Number.isFinite).sort((a,b)=>a-b);
  if(abs.length!==samples.length)return false;
  const median=abs[Math.floor(abs.length/2)],peak=abs.at(-1);
  if(peak<.012||peak<Math.max(.001,median)*12)return false;
  const limit=Math.max(.012,median*10);
  const fraction=abs.filter(a=>a>limit).length/abs.length;
  return fraction>0&&fraction<=.015;
}

class AdaptivePolicy {
  constructor(){this.reset();}
  reset(){this.band="unknown";this.pending=null;this.since=0;this.impulseUntil=-Infinity;this.impulseHits=0;this.furnace=false;this.solar=false;this.input=new InputNoiseEstimator();}
  observeImpulse(evidence,now){
    this.impulseHits=evidence?Math.min(3,this.impulseHits+1):Math.max(0,this.impulseHits-1);
    if(this.impulseHits>=2)this.impulseUntil=now+2000;
  }
  update(engine,input,now){
    const s=input.snr;
    let candidate=s==null?"unknown":s<=-5?"weak":s<5?"mid":s<12?"strong":"veryStrong";
    // Two dB deadband at each boundary, in addition to the dwell.
    if(s!=null){const bounds={weak:[-Infinity,-5],mid:[-5,5],strong:[5,12],veryStrong:[12,Infinity]};const b=bounds[this.band];if(b&&s>=b[0]-1&&s<=b[1]+1)candidate=this.band;}
    if(s==null){this.band="unknown";this.pending=null;}
    else if(candidate===this.band){this.pending=null;}
    else if(candidate!==this.pending){this.pending=candidate;this.since=now;}
    else if(now-this.since>=2000){this.band=candidate;this.pending=null;}
    const noise=this.furnace&&this.solar?"mixed":this.furnace?"furnace":this.solar?"solar":input.diffuse?"diffuse":"unknown";
    return selectProfile(engine,noise,this.band,now<this.impulseUntil);
  }
}
const SSBAdaptiveRx={selectProfile,FurnaceAcquisition,InputNoiseEstimator,impulseEvidence,AdaptivePolicy};
if(typeof module!=='undefined'&&module.exports)module.exports=SSBAdaptiveRx;
if(typeof window!=='undefined')window.SSBAdaptiveRx=SSBAdaptiveRx;
