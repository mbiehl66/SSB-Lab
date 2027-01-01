// SSB Speech Lab v4aw.10 — maintained source module.
// Rebuild executable AudioWorklets with: python3 build_worklets.py
// Coefficient/state owners for common and neural receiver bandpass/notch filters.
class CommonNotch {
  constructor(fs){this.fs=fs;this.z1=0;this.z2=0;this.freq=0;this.b0=1;this.b1=0;this.b2=0;this.a1=0;this.a2=0;}
  set(freq,width){
    freq=Math.max(50,Math.min(this.fs*0.45,freq));
    width=Math.max(2,Math.min(800,width));
    if(Math.abs(freq-this.freq)<0.15&&this.width===width)return;
    this.freq=freq;this.width=width;
    const w=2*Math.PI*freq/this.fs,Q=freq/width;
    const a=Math.sin(w)/(2*Q),d=1+a;
    this.b0=1/d;this.b1=-2*Math.cos(w)/d;this.b2=1/d;
    this.a1=-2*Math.cos(w)/d;this.a2=(1-a)/d;
  }
  tick(x){let y=this.b0*x+this.z1;this.z1=this.b1*x-this.a1*y+this.z2;this.z2=this.b2*x-this.a2*y;return y;}
}


class Notch {
  constructor(fs){this.fs=fs;this.z1=0;this.z2=0;this.freq=0;this.b0=1;this.b1=0;this.b2=0;this.a1=0;this.a2=0;}
  set(freq,width){
    freq=Math.max(50,Math.min(this.fs*0.45,freq));
    width=Math.max(2,Math.min(80,width));
    if(Math.abs(freq-this.freq)<0.15&&this.width===width)return;
    this.freq=freq;this.width=width;
    const w=2*Math.PI*freq/this.fs,Q=freq/width;
    const a=Math.sin(w)/(2*Q),d=1+a;
    this.b0=1/d;this.b1=-2*Math.cos(w)/d;this.b2=1/d;
    this.a1=-2*Math.cos(w)/d;this.a2=(1-a)/d;
  }
  tick(x){let y=this.b0*x+this.z1;this.z1=this.b1*x-this.a1*y+this.z2;this.z2=this.b2*x-this.a2*y;return y;}
}

// Four-pole Butterworth high/low filters; biquad coefficients update only when
// either cutoff changes. Audio remains continuous while the sliders move.
class Biquad {
  constructor(fs,type,Q){this.fs=fs;this.type=type;this.Q=Q;this.z1=0;this.z2=0;this.freq=0;}
  set(freq){
    freq=Math.min(.45*this.fs,Math.max(40,freq));
    if(Math.abs(freq-this.freq)<.5)return;
    this.freq=freq;
    const w=2*Math.PI*freq/this.fs,c=Math.cos(w),sn=Math.sin(w),a=sn/(2*this.Q);
    const d=1+a;
    this.b0=((this.type==='hp'?(1+c):(1-c))/2)/d;
    this.b1=(this.type==='hp'?-(1+c):(1-c))/d;
    this.b2=this.b0;this.a1=(-2*c)/d;this.a2=(1-a)/d;
  }
  tick(x){const y=this.b0*x+this.z1;this.z1=this.b1*x-this.a1*y+this.z2;this.z2=this.b2*x-this.a2*y;return y;}
}


class RxNotch {
 constructor(fs){this.fs=fs;this.z1=0;this.z2=0;this.freq=0;this.width=0;this.b0=1;this.b1=0;this.b2=0;this.a1=0;this.a2=0;}
 set(freq,width){freq=Math.max(50,Math.min(this.fs*.45,freq));width=Math.max(2,Math.min(800,width));
  if(Math.abs(freq-this.freq)<.15 && this.width===width)return;
  this.freq=freq;this.width=width;const w=2*Math.PI*freq/this.fs,Q=freq/width,a=Math.sin(w)/(2*Q),d=1+a;
  this.b0=1/d;this.b1=-2*Math.cos(w)/d;this.b2=1/d;this.a1=-2*Math.cos(w)/d;this.a2=(1-a)/d;
 }
 tick(x){const y=this.b0*x+this.z1;this.z1=this.b1*x-this.a1*y+this.z2;this.z2=this.b2*x-this.a2*y;return y;}
}
class RxBiquad {
 constructor(fs,type,Q){this.fs=fs;this.type=type;this.Q=Q;this.z1=0;this.z2=0;this.freq=0;}
 set(freq){freq=Math.min(.45*this.fs,Math.max(40,freq));if(Math.abs(freq-this.freq)<.5)return;this.freq=freq;
  const w=2*Math.PI*freq/this.fs,c=Math.cos(w),sn=Math.sin(w),a=sn/(2*this.Q),d=1+a;
  this.b0=((this.type==='hp'?(1+c):(1-c))/2)/d;
  this.b1=(this.type==='hp'?-(1+c):(1-c))/d;
  this.b2=this.b0;this.a1=(-2*c)/d;this.a2=(1-a)/d;
 }
 tick(x){const y=this.b0*x+this.z1;this.z1=this.b1*x-this.a1*y+this.z2;this.z2=this.b2*x-this.a2*y;return y;}
}
// The 8th-order filter runs only while it is selected or fading out. When it is
// selected, it starts from rest under the 30 ms fade.
function sharpBandpass(ctx,x,standard,selected){
 if(!selected&&ctx.sharpBlend<1e-6){
  if(ctx.sharpBlend||!ctx.sharpRested){ctx.sharpBlend=0;ctx.sharpRested=true;for(const f of ctx.hpSharp)f.z1=f.z2=0;for(const f of ctx.lpSharp)f.z1=f.z2=0;}
  return standard;
 }
 ctx.sharpRested=false;
 let y=x;for(const f of ctx.hpSharp)y=f.tick(y);for(const f of ctx.lpSharp)y=f.tick(y);
 ctx.sharpBlend+=((selected?1:0)-ctx.sharpBlend)*ctx.sharpFade;
 return y;
}
// A cleared ring blanker: in the kernel when it runs there.
function clearBlanker(owner){
 if(owner.receiver){owner.receiver.resetBlanker();return null;}
 return owner.fs===48000?new AdaptiveRingBlankerV3(owner.fs,{lookaheadMs:12}):null;
}
class RxFrontEnd {
 constructor(fs){this.fs=fs;this.envelope=.015;this.lastSample=0;this.blankRun=0;this.impulses=0;this.params={enable_bandpass:true,enable_blanker:true,enable_notch:true,band_low:250,band_high:2950,band_order:4,blank_threshold:11,blank_max_ms:2,blanker_mode:'classic',notch:.7,notch_width:8};
  this.hp=[.5411961001,1.3065629649].map(q=>new RxBiquad(fs,'hp',q));
  this.lp=[.5411961001,1.3065629649].map(q=>new RxBiquad(fs,'lp',q));
  const qs=[.5097955791,.6013448869,.8999762231,2.5629154477];
  this.hpSharp=qs.map(q=>new RxBiquad(fs,'hp',q));
  this.lpSharp=qs.map(q=>new RxBiquad(fs,'lp',q));
  for(const h of [...this.hp,...this.hpSharp])h.set(250);
  for(const l of [...this.lp,...this.lpSharp])l.set(2950);
  this.sharpBlend=0;this.sharpFade=1-Math.exp(-1/(fs*.03));
  this.bank=new ReceiverNotchBank(this.fs);this.notches=this.bank.all;this.furnaceSpectrum=null;this.inputPower=1e-7;this.outputPower=1e-7;this.alpha=1-Math.exp(-1/(fs*.45));
  this.envAlpha=1-Math.exp(-1/(fs*.085));this.notchFadeAlpha=1-Math.exp(-1/(fs*.03));
  this.receiver=ReceiverKernel.create(this);this.v3Blanker=clearBlanker(this);
 }
 configure(params){const previous=this.params.blanker_mode,oldEnabled=this.params.enable_blanker;Object.assign(this.params,params||{});configureFurnaceSpectrum(this,this.params.furnace_detector);if((previous!==this.params.blanker_mode || oldEnabled!==this.params.enable_blanker))this.v3Blanker=clearBlanker(this);for(const h of [...this.hp,...this.hpSharp])h.set(this.params.band_low);for(const l of [...this.lp,...this.lpSharp])l.set(this.params.band_high);if(this.receiver)this.receiver.stale=true;}
 setNotches(items,solarComb){
  if(this.receiver)this.receiver.setNotches(items);else this.bank.set(items);
  this.notches=this.bank.all;
 }
 tick(x){const p=this.params;
  const thr=Number(p.blank_threshold),maxRun=Math.max(1,Math.round(Number(p.blank_max_ms)*this.fs/1000));
  const raw=blankReceiverSample(x,this,p.enable_blanker,thr,maxRun,this.envAlpha,p.blanker_mode);
  let bp=raw;for(const f of this.hp)bp=f.tick(bp);for(const f of this.lp)bp=f.tick(bp);
  const bs=sharpBandpass(this,raw,bp,p.band_order===8);
  let y=p.enable_bandpass?(bp+(bs-bp)*this.sharpBlend):raw;
  y=this.bank.tick(y,p.enable_notch?Math.max(0,Math.min(1,Number(p.notch))):0);
  this.inputPower+=(x*x-this.inputPower)*this.alpha;
  this.outputPower+=(y*y-this.outputPower)*this.alpha;
  return y;
 }
 rms(index){return 10*Math.log10(Math.max(1e-14,index===0?this.inputPower:this.outputPower));}
}


// Shared front-end processor used by the conventional/receiver graph.
class CommonFrontEndCore extends AudioWorkletProcessor {
 constructor(){
  super();this.fs=sampleRate;this.samples=0;this.envelope=.015;this.impulses=0;this.lastSample=0;this.blankRun=0;
  const qs=[.5411961001,1.3065629649];
  this.hp=qs.map(q=>new Biquad(this.fs,'hp',q));
  this.lp=qs.map(q=>new Biquad(this.fs,'lp',q));
  const sharpQs=[.5097955791,.6013448869,.8999762231,2.5629154477];
  this.hpSharp=sharpQs.map(q=>new Biquad(this.fs,'hp',q));
  this.lpSharp=sharpQs.map(q=>new Biquad(this.fs,'lp',q));
  for(const h of [...this.hp,...this.hpSharp])h.set(250);
  for(const l of [...this.lp,...this.lpSharp])l.set(2950);
  this.sharpBlend=0;this.sharpFade=1-Math.exp(-1/(this.fs*.03));
  this.params={enable_bandpass:true,enable_blanker:true,enable_notch:true,band_low:250,band_high:2950,band_order:4,blank_threshold:11,blank_max_ms:2,blanker_mode:'classic',notch:.7,notch_width:8};
  this.bank=new ReceiverNotchBank(this.fs);this.notches=this.bank.all;this.furnaceSpectrum=null;this.inputPower=1e-7;this.outputPower=1e-7;this.alpha=1-Math.exp(-1/(this.fs*.45));
  this.receiver=ReceiverKernel.create(this);this.v3Blanker=clearBlanker(this);
  this.port.onmessage=e=>this.onMessage(e.data);
 }
 onMessage(m){
  if(m.type==='resetBlanker'){this.v3Blanker=clearBlanker(this);return;}
  if(m.type==='parameters'){
   const previous=this.params.blanker_mode,oldEnabled=this.params.enable_blanker;
   Object.assign(this.params,m.params||{});configureFurnaceSpectrum(this,this.params.furnace_detector);
   if((previous!==this.params.blanker_mode || oldEnabled!==this.params.enable_blanker))this.v3Blanker=clearBlanker(this);
   for(const h of [...this.hp,...this.hpSharp])h.set(this.params.band_low);
   for(const l of [...this.lp,...this.lpSharp])l.set(this.params.band_high);
   if(this.receiver)this.receiver.stale=true;
  } else if(m.type==='notches'){
   if(this.receiver)this.receiver.setNotches(m.notches);else this.bank.set(m.notches);
   this.notches=this.bank.all;
  }
 }
 process(inputs,outputs){
  const input=inputs[0]?.[0],out=outputs[0]?.[0];
  if(!out)return true;
  if(this.receiver&&out.length===128){
   out.set(this.receiver.run(input,outputs));this.samples+=128;
   if(input&&this.furnaceSpectrum?.pushBlock(input))this.reportFurnace();
   this.reportLevels(128);return true;
  }
  const envAlpha=1-Math.exp(-1/(this.fs*.085));
  const thr=Number(this.params.blank_threshold);
  const maxRun=Math.max(1,Math.round(this.params.blank_max_ms*this.fs/1000));
  const strength=Math.max(0,Math.min(1,Number(this.params.notch)));
  const depthAlpha=1-Math.exp(-1/(this.fs*.03));
  for(let i=0;i<out.length;i++){
   const x=input?input[i]:0;
   const raw=blankReceiverSample(x,this,this.params.enable_blanker,thr,maxRun,envAlpha,this.params.blanker_mode);
   let bp=raw;for(const f of this.hp)bp=f.tick(bp);for(const f of this.lp)bp=f.tick(bp);
   const bs=sharpBandpass(this,raw,bp,this.params.band_order===8);
   let y=this.params.enable_bandpass?(bp+(bs-bp)*this.sharpBlend):raw;
   y=this.bank.tick(y,this.params.enable_notch?strength:0);
   if(outputs[1]?.[0])outputs[1][0][i]=this.bank.afterFurnace;
   if(outputs[2]?.[0])outputs[2][0][i]=this.bank.afterSolar;
   if(this.furnaceSpectrum?.push(x))this.reportFurnace();
   out[i]=y;
   this.inputPower+=(x*x-this.inputPower)*this.alpha;
   this.outputPower+=(y*y-this.outputPower)*this.alpha;
   this.samples++;
  }
  this.reportLevels(out.length);
  return true;
 }
 reportFurnace(){this.port.postMessage({type:'furnaceSpectrum',db:this.furnaceSpectrum.db,hz:12000/1024});}
 reportLevels(length){
  if(this.samples%15360<length) this.port.postMessage({type:'meter',impulses:this.impulses,notches:this.notches.length,
   rms_demod_db:10*Math.log10(Math.max(this.inputPower,1e-14)),
   rms_stage12_db:10*Math.log10(Math.max(this.outputPower,1e-14))});
 }
}


// Conventional receiver: bandpass/notch stages; audio routing remains in controller.
function initializeConventionalInterference(ctx){
    const qs=[0.5411961,1.30656296];
    ctx.hp=qs.map(q=>new Biquad(ctx.fs,'hp',q));
    ctx.lp=qs.map(q=>new Biquad(ctx.fs,'lp',q));
    for(const f of ctx.hp)f.set(250);
    for(const f of ctx.lp)f.set(2950);
    ctx.notches=[];ctx.notchWidth=8;ctx.notchStrength=0.70;
}
function configureConventionalInterference(ctx){
      for(const f of ctx.hp)f.set(ctx.params.band_low);
      for(const f of ctx.lp)f.set(ctx.params.band_high);
      for(const n of ctx.notches)n.set(n.freq,n.width||ctx.notchWidth);
}
function updateConventionalNotches(ctx,m){
      const peaks=(m.notches||m.freqs||[]).slice(0,m.solarComb?48:8);
      const old=ctx.notches;
      ctx.notches=peaks.map(item=>{
        const t=typeof item==='number'?{freq:item,width:ctx.notchWidth,depth:1}:item;
        let n=old.find(x=>Math.abs(x.freq-t.freq)<Math.max(16,t.width||8));
        if(!n)n=new Notch(ctx.fs);
        n.set(t.freq,t.width||ctx.notchWidth);
        n.depth=Math.max(0,Math.min(1,Number(t.depth??1)));
        return n;
      });
}
function filterConventionalBandpass(ctx,x){
      if(!ctx.params.enable_bandpass)return x;
      let filtered=x;
      for(const f of ctx.hp)filtered=f.tick(filtered);
      for(const f of ctx.lp)filtered=f.tick(filtered);
      return filtered;
}
function applyConventionalNotches(ctx,xb){
      if(ctx.params.enable_notch){
        for(const notch of ctx.notches){
          const filtered=notch.tick(xb);
          xb+=(filtered-xb)*ctx.notchStrength*notch.depth;
        }
      }
      return xb;
}
