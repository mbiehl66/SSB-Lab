// SSB Speech Lab v4aw.10 — maintained source module.
// Rebuild executable AudioWorklets with: python3 build_worklets.py
class SpeechAwareRMS {
  constructor(fs) {
    this.fs=fs; this.refPower=1e-7;this.procPower=1e-7;
    this.fastPower=1e-7;this.floorPower=1e-7;this.modBasePower=1e-7;
    this.aModBase=1-Math.exp(-1/(fs*.75));
    this.gain=1;this.hang=0;this.quiet=0;this.seen=0;this.active=false;this.limited=false;
    this.highEvidenceSamples=0;this.trustedSpeech=false;this.pauseGain=1;
    
    this.pauseOpen=1-Math.exp(-1/(fs*.012)); // reopen promptly at speech onset
    this.pauseClose=1-Math.exp(-1/(fs*.20));
    this.levels=[1e-7,1e-7,1e-7];
    this.aFast=1-Math.exp(-1/(fs*.045));
    this.aSlow=1-Math.exp(-1/(fs*.8));
    this.aOutput=1-Math.exp(-1/(fs*.45));
    this.aGainUp=1-Math.exp(-1/(fs*.60));
    this.aGainDown=1-Math.exp(-1/(fs*.12));
    this.aReset=1-Math.exp(-1/(fs*8));
    // 24 dB headroom can restore neural models whose output is much quieter
    // than the common receiver reference; peak control lives AFTER this AGC.
    this.maxBoost=Math.pow(10,24/20);this.minGain=1/this.maxBoost;
    // Suppression knee for level restoration. Neural models lose level as well
    // as noise, so the neural engine gets a wider knee and a nonzero floor
    // (both set from the UI). The floor keeps weak speech audible after the
    // model has attenuated it; the final limiter absorbs the extra peaks.
    this.restoreTaperDb=12;this.restoreFloor=0;
    this.targetDb=0;
    this.audibleTargetEnabled=false;this.audibleTargetDb=-24;
    this.absoluteGainDb=0;
    const rate=t=>1-Math.exp(-1/(fs*t));
    this.aFloor={start:rate(.12),down:rate(.30),active:rate(15),idle:rate(3)};
    this.pauseFloors=[Math.pow(10,-30/20),Math.pow(10,-10/20)];
  }
  // Diagnostics in dB, calculated when read instead of for every sample.
  get modulationDb(){return 10*Math.log10(this.modulation());}
  get snrProxy(){return 10*Math.log10(Math.max(1e-6,this.floorRatio()));}
  get suppressionDb(){return 10*Math.log10(Math.max(this.refPower,1e-12)/Math.max(this.procPower,1e-12));}
  get pauseAttenuationDb(){return Math.round(200*Math.log10(Math.max(this.pauseGain,1e-8)))/10;}
  modulation(){return Math.max(1e-10,this.fastPower)/Math.max(1e-10,this.modBasePower);}
  floorRatio(){return this.fastPower/Math.max(1e-10,this.floorPower);}
  step(ref,post12,proc,enabled=true,hasPost12=true,vadSpeechFraction=0,vadInhibitGain=false) {
    const pow=ref*ref;
    this.fastPower+=(pow-this.fastPower)*this.aFast;
    // Estimate receiver noise floor using a slow upward, faster downward
    // envelope; do not chase individual syllables upward.
    const f=this.fastPower;
    // A slowly varying reference envelope reveals modulated weak speech that
    // never rises far enough above the noise floor to trigger the old detector.
    // This is an energy proxy, not a neural VAD: flat receiver noise is ignored.
    // Startup calibration: avoid treating a constant noise bed as modulation.
    const calibrating=this.seen<this.fs*.60;
    if(calibrating)this.modBasePower=f;
    else this.modBasePower+=(f-this.modBasePower)*this.aModBase;
    const modulation=this.modulation();
    this.seen++;
    // During initial calibration use the receiver noise itself as baseline,
    // rather than treating the startup envelope rise as a voice onset.
    const aFloor=calibrating?this.aFloor.start:(f<this.floorPower?this.aFloor.down:(this.active?this.aFloor.active:this.aFloor.idle));
    this.floorPower+=(f-this.floorPower)*aFloor;
    const ratio=this.floorRatio();
    // Thresholds are power ratios of 0.21, 0.55, 0.30 and 2.1 dB.
    // Optional WebRTC GMM evidence supplements (never vetoes) the proven
    // modulation detector. Mild modulation or energy-rise corroboration is
    // required to reduce false positives from narrow-band noise and carriers.
    const vadEvidence=vadSpeechFraction>=.80 &&
      (modulation>1.0495424286523 || ratio>1.1350108156723);
    const evidence=!calibrating && f>1e-8 &&
      (ratio>2.2 || modulation>1.0715193052376 || vadEvidence);
    // Require persistent, strong speech energy above the estimated floor
    // before allowing stronger pause attenuation. This is NOT a voice classifier.
    const strong=evidence && (ratio>4.0 || modulation>1.6218100973589);
    this.highEvidenceSamples=strong?Math.min(this.fs,this.highEvidenceSamples+1):Math.max(0,this.highEvidenceSamples-3);
    if(this.highEvidenceSamples>this.fs*.075)this.trustedSpeech=true;
    // Never train suppression from a constant noise-only baseline.
    if(this.quiet>this.fs*8)this.trustedSpeech=false;
    if(evidence)this.hang=Math.round(.24*this.fs);
    else if(this.hang>0)this.hang--;
    this.active=this.hang>0;
    this.quiet=this.active?0:this.quiet+1;
    this.levels[0]+=(pow-this.levels[0])*this.aOutput;
    if(hasPost12)this.levels[1]+=((post12*post12)-this.levels[1])*this.aOutput;
    else this.levels[1]=NaN;
    // Train the comparator only on probable speech. Noise-only segments
    // cannot increase target gain, and existing gain is held for readability.
    if(this.active && !vadInhibitGain){
      // Matched-time comparison: input and processed channels must be aligned.
      this.refPower+=(((hasPost12?post12:ref)**2)-this.refPower)*this.aSlow;
      this.procPower+=((proc*proc)-this.procPower)*this.aSlow;
    }
    // A large processed/reference gap is the signature of a model that has
    // removed stationary noise. Use it to close the noise-only gate even when
    // the energy detector mistakes blower modulation for speech.
    const suppressionDb=enabled?this.suppressionDb:0; // only used when enabled
    let target=1;
    if(enabled){
      target=Math.sqrt(Math.max(this.refPower,1e-12)/Math.max(this.procPower,1e-12));
      // Optional speech-only listening target. Quiet original RX should not
      // impose an inaudible final level after neural suppression. Unlike
      // conventional AGC this NEVER estimates target gain during silence.
      // VAD/energy corroboration enters through this.active; still conservative.
      if(this.audibleTargetEnabled && this.active && this.procPower>1e-10){
        const speechPower=Math.pow(10,this.audibleTargetDb/10);
        target=Math.max(target,Math.sqrt(speechPower/this.procPower));
      }
      target=Math.max(this.minGain,Math.min(this.audibleTargetEnabled?Math.pow(10,36/20):this.maxBoost,target));
      // Do not restore what a strong suppressor removed.  Otherwise small
      // suppression fluctuations swing the AGC by many dB (audible pumping).
      const restore=Math.max(this.restoreFloor,Math.min(1,1-suppressionDb/this.restoreTaperDb));
      target=1+(target-1)*restore;
      this.targetDb=20*Math.log10(target);
      this.absoluteGainDb=this.audibleTargetEnabled?this.targetDb:0;
    }
    // A valid, sustained negative CNN-GRU v7 decision can VETO gain increases.
    // It must never hard-mute, lower the reference, or forcibly erase a weak word.
    // Do not change the mask/noise suppressors: this is output-level control only.
    if(vadInhibitGain)target=Math.min(target,this.gain);
    // In uncertain/noise-only intervals never increase gain. Gentle recovery
    // toward unity only when current gain is greater than one, without pops.
    if(!this.active){
      // In pauses never chase the falling enhanced RMS with extra gain.
      // After 8 seconds of inactivity relax excessive gain toward unity;
      // this prevents amplified hiss persisting through long gaps.
      const relax=this.quiet>this.fs*8.0 && this.gain>1;
      if(relax)target=1;
      else target=Math.min(target,this.gain);
      if(!enabled)target=1;
    }
    const a=(!this.active && this.quiet>this.fs*8.0 && this.gain>1)
      ? this.aReset : (target<this.gain?this.aGainDown:this.aGainUp);
    this.gain+=(target-this.gain)*a;
    // Moderate noise-only *pause* reduction after high-confidence speech,
    // using an attack/hold/release so uncertain or weak syllables remain audible.
    // A scalar output gain cannot remove noise under simultaneous speech.
    // Gate only after a real speech pause: at strong suppression the
    // processed/reference gap stays high between syllables, and gating on that
    // alone closed and reopened the output every syllable (audible pumping).
    const suppressedNoise=!this.trustedSpeech && suppressionDb>12;
    const quietEnough=!this.active && this.quiet>this.fs*.45;
    const noiseOnly=suppressedNoise && !this.active && this.quiet>this.fs*2.0;
    const safePause=enabled && quietEnough &&
      (this.trustedSpeech || this.quiet>this.fs*2.0 || suppressedNoise);
    const pauseTarget=safePause?this.pauseFloors[noiseOnly?0:1]:1;
    const aPause=pauseTarget<this.pauseGain?this.pauseClose:this.pauseOpen;
    this.pauseGain+=(pauseTarget-this.pauseGain)*aPause;
    return proc*this.gain*this.pauseGain;
  }
  finalize(y) {
    // C1-continuous soft knee: unity slope below -1.72 dBFS, then approaches
    // 0.985 without ever hard-clipping. No ringing, overshoot or added delay.
    const knee=.82, range=.165, peak=Math.abs(y);
    this.limited=peak>knee;
    if(peak>knee)y=Math.sign(y)*(knee+range*(1-Math.exp(-(peak-knee)/range)));
    return y;
  }
  db(index) {const v=this.levels[index];return Number.isFinite(v)?Math.round(10*Math.log10(Math.max(1e-14,v))*10)/10:null;}
  gainDb(){return Math.round(200*Math.log10(Math.max(this.gain,1e-8)))/10;}
}




// SHARED speech-band selection: identical cutoffs and selectable Butterworth
// order to the upstream receiver front-end. The final instance removes any
// out-of-band energy recreated by neural processing, mixing or peak control.
// Two independent causal filters (one before + one after DSP) are deliberate.
class FinalAudioBandLimit {
 constructor(fs){
  this.fs=fs;this.target=2950;this.freq=2950;this.lowTarget=250;this.lowFreq=250;
  this.order=4;this.sharpBlend=0;this.mix=0;this.enabled=true;
  this.standardQ=[.5411961001,1.3065629649];
  this.sharpQ=[.5097955791,.6013448869,.8999762231,2.5629154477];
  const make=(qs)=>qs.map(Q=>({Q,z1:0,z2:0,b0:0,b1:0,b2:0,a1:0,a2:0}));
  this.standardHP=make(this.standardQ);this.standardLP=make(this.standardQ);
  this.sharpHP=make(this.sharpQ);this.sharpLP=make(this.sharpQ);
  this.coeffs();
  this.mixAlpha=1-Math.exp(-1/(fs*.035));
  this.sharpAlpha=1-Math.exp(-1/(fs*.03));
 }
 setCoeffs(section, fc, highpass){
  const w=2*Math.PI*fc/this.fs,co=Math.cos(w),sn=Math.sin(w);
  for(const s of section){
   const a=sn/(2*s.Q),d=1+a;
   s.b0=(highpass?(1+co):(1-co))/(2*d);
   s.b1=(highpass?-(1+co):(1-co))/d;
   s.b2=s.b0;s.a1=-2*co/d;s.a2=(1-a)/d;
  }
 }
 coeffs(){
  this.setCoeffs(this.standardHP,this.lowFreq,true);
  this.setCoeffs(this.standardLP,this.freq,false);
  this.setCoeffs(this.sharpHP,this.lowFreq,true);
  this.setCoeffs(this.sharpLP,this.freq,false);
 }
 prepareBlock(){
  const next=this.freq+(this.target-this.freq)*.08;
  const lowNext=this.lowFreq+(this.lowTarget-this.lowFreq)*.08;
  if(Math.abs(next-this.freq)>.02 || Math.abs(lowNext-this.lowFreq)>.02){
   this.freq=next;this.lowFreq=lowNext;this.coeffs();
  }
 }
 cascade(input,hp,lp){
  let y=input;
  for(const s of hp){const z=s.b0*y+s.z1;
   s.z1=s.b1*y-s.a1*z+s.z2;s.z2=s.b2*y-s.a2*z;y=z;}
  for(const s of lp){const z=s.b0*y+s.z1;
   s.z1=s.b1*y-s.a1*z+s.z2;s.z2=s.b2*y-s.a2*z;y=z;}
  return y;
 }
 tick(x){
  const standard=this.cascade(x,this.standardHP,this.standardLP);
  let y=standard;
  // As in the receiver: the 8th-order filter runs only while it is audible.
  if(this.order===8||this.sharpBlend>=1e-6){
   const sharp=this.cascade(x,this.sharpHP,this.sharpLP);this.sharpRested=false;
   this.sharpBlend+=((this.order===8?1:0)-this.sharpBlend)*this.sharpAlpha;
   y=standard+(sharp-standard)*this.sharpBlend;
  }else if(!this.sharpRested){
   this.sharpBlend=0;this.sharpRested=true;
   for(const s of this.sharpHP)s.z1=s.z2=0;for(const s of this.sharpLP)s.z1=s.z2=0;
  }
  this.mix+=((this.enabled?1:0)-this.mix)*this.mixAlpha;
  return x+(y-x)*this.mix;
 }
}


// Loudness target: ITU-R BS.1770-4 K-weighting and a rolling 3 s short-term
// measure, then a slow gain that brings speech to a fixed output loudness.
// This is deliberately the LAST level stage before the peak guard, so the
// same processed audio reaches local speakers and the remote monitor stream.
class LufsTarget {
 constructor(fs){
  this.fs=fs;
  // BS.1770-4 K-weighting (pre-filter high shelf, then the RLB high-pass).
  this.s1b=[1.53512485958697,-2.69169618940638,1.19839281085285];
  this.s1a=[1,-1.69065929318241,0.73248077421585];
  this.s2b=[1,-2,1];
  this.s2a=[1,-1.99004745483398,0.99007225036621];
  this.z11=0;this.z12=0;this.z21=0;this.z22=0;
  this.blockLen=Math.round(fs*.4);
  this.fill=0;this.sum=0;this.speechSum=0;this.speechCount=0;this.speechLast=-1e12;this.strictLast=null;
  this.blocks=new Float64Array(8);   // 400 ms each -> 3.2 s short-term window
  this.blockAt=0;this.blockCount=0;
  this.lufs=null;this.fastLufs=null;this.validAt=-1e12;this.samples=0;
  this.gain=1;this.target=1;
  // 150 ms pull-down catches a loud burst; 1.5 s release keeps the gain stable.
  this.aAttack=1-Math.exp(-1/(fs*.15));
  this.aRelease=1-Math.exp(-1/(fs*1.5));
  this.enabled=true;this.targetDb=-14;
 }
 kWeight(x){
  const y1=this.s1b[0]*x+this.z11;
  this.z11=this.s1b[1]*x-this.s1a[1]*y1+this.z12;
  this.z12=this.s1b[2]*x-this.s1a[2]*y1;
  const y2=this.s2b[0]*y1+this.z21;
  this.z21=this.s2b[1]*y1-this.s2a[1]*y2+this.z22;
  this.z22=this.s2b[2]*y1-this.s2a[2]*y2;
  return y2;
 }
 /* Measure the sample that actually reaches the listener. Metering a stage
    earlier measured energy the final band limit removes, which biased the
    target low; the correction is therefore applied one block behind. */
 measure(x,vadFraction,trustedSpeech=null){
  if(!this.enabled)return;
  this.samples++;
  const k=this.kWeight(x);
  const strict=trustedSpeech!==null;
  if(strict!==this.strictLast){this.blocks.fill(0);this.blockAt=0;this.blockCount=0;this.fill=0;this.sum=0;this.speechSum=0;this.speechCount=0;this.strictLast=strict;}
  this.sum+=k*k;
  if(trustedSpeech){
   if(this.samples-this.speechLast>this.fs*.5){this.blocks.fill(0);this.blockAt=0;this.blockCount=0;this.speechSum=0;this.speechCount=0;}
   this.speechLast=this.samples;this.speechSum+=k*k;this.speechCount++;
  }
  if(++this.fill<this.blockLen)return;
  const ms=this.sum/this.blockLen;
  this.fill=0;this.sum=0;
  const blockLufs=-0.691+10*Math.log10(Math.max(ms,1e-20));
  // One-block loudness for the meter: the 3 s figure is too slow to watch a
  // syllable or a peak.
  if(blockLufs>-70)this.fastLufs=blockLufs;
  // Only speech-like blocks may move the target: VAD evidence or a block
  // clearly above the noise floor. Room noise must never set the loudness.
  const speech=strict?(trustedSpeech&&this.speechCount>=this.fs*.10):(vadFraction>.2)||Math.sqrt(ms)>Math.pow(10,-50/20);
  const speechMs=strict?this.speechSum/Math.max(1,this.speechCount):ms;
  this.speechSum=0;this.speechCount=0;
  // In CNN-GRU guard mode, noise-only samples never enter the gain estimator.
  if(strict&&!speech)return;
  this.blocks[this.blockAt]=(-.691+10*Math.log10(Math.max(speechMs,1e-20)))>-70?speechMs:0;
  this.blockAt=(this.blockAt+1)%this.blocks.length;
  if(this.blockCount<this.blocks.length)this.blockCount++;
  let total=0,count=0;
  for(let i=0;i<this.blockCount;i++){const p=this.blocks[i];if(p>0){total+=p;count++;}}
  if(!count){this.lufs=null;return;}
  if(!speech)return;
  // BS.1770 relative gate: pauses inside the window must not drag the
  // measured loudness down, or speech would be pushed above the target.
  const gate=(total/count)*.1;
  let gated=0,gatedCount=0;
  for(let i=0;i<this.blockCount;i++){
   const p=this.blocks[i];
   if(p>=gate){gated+=p;gatedCount++;}
  }
  const mean=gatedCount?gated/gatedCount:total/count;
  this.lufs=-0.691+10*Math.log10(mean);
  this.validAt=this.samples;
  // The measurement already contains the current gain, so correct it
  // multiplicatively; a plain delta would settle where the two gains meet.
  const wanted=20*Math.log10(Math.max(this.gain,1e-8))+this.targetDb-this.lufs;
  this.target=Math.pow(10,Math.max(-12,Math.min(18,wanted))/20);
 }
 gainNow(speaking,strict=false){
  if(!this.enabled)return 1;
  if(strict&&!speaking)return this.gain;
  // After 3 s without a usable measurement, go back to unity instead of
  // holding a boost that would only amplify hiss.
  if(!strict&&this.samples-this.validAt>this.fs*3)this.target=1;
  const up=this.target>this.gain;
  // Never lift the gain between words: that is what raised the noise floor.
  // Pulling down is always allowed, so peaks are still caught quickly.
  if(up&&!speaking)return this.gain;
  const a=up?this.aRelease:this.aAttack;
  this.gain+=(this.target-this.gain)*a;
  return this.gain;
 }
 db(){return this.lufs===null?null:Math.round(this.lufs*10)/10;}
 fastDb(){return this.fastLufs===null?null:Math.round(this.fastLufs*10)/10;}
 gainDb(){return Math.round(200*Math.log10(Math.max(this.gain,1e-8)))/10;}
}

// The fixed-gain output (SSB) in WebAssembly. Field order: Output in kernel.c.
const OUTPUT_FIELDS={
 alc:[['fastPower','floorPower','modBasePower','refPower','procPower','gain','pauseGain','seen','hang','quiet','active','highEvidenceSamples','trustedSpeech','limited',
  'fs','aFast','aModBase','aOutput','aSlow','aReset','aGainDown','aGainUp','pauseClose','pauseOpen'],14,['active','trustedSpeech','limited']],
 timeGate:[['power','gain','opened','count','up','down','th','close','floor','holdSamples','openAlpha','closeAlpha'],4,['opened']],
 stage:[['manualGain','fade','peakGain','softLimitCount','bypass','gain','manualAlpha','fadeTarget','fadeRate','aPeakAttack','aPeakRelease'],4],
 bandLimit:[['sharpBlend','sharpRested','mix','sharpAlpha','enabled','mixAlpha'],3,['sharpRested']],
};
class OutputKernel{
 static create(stage){const kernel=Kernel.create(2);return kernel&&new OutputKernel(stage,kernel);}
 constructor(stage,kernel){
  this.stage=stage;this.kernel=kernel;this.state=kernel.array('state',Float64Array,64);this.filters=kernel.array('filters',Float64Array,12*7);
  let at=0;this.groups=Object.entries(OUTPUT_FIELDS).map(([name,[names,changing,flags]])=>{const g=[name==='stage'?stage:stage[name],new KernelFields(this.state,at,names,changing,flags)];at+=names.length;return g;});
  this.rest=at;for(const name of ['input','reference','output','pre'])this[name]=kernel.array(name,Float32Array,128);
 }
 run(input,reference,out,pre){
  const s=this.stage,{alc,bandLimit:b,timeGate}=s,v=this.state,r=this.rest;
  if(input)this.input.set(input);else this.input.fill(0);
  if(reference)this.reference.set(reference);
  for(const [object,fields] of this.groups)fields.push(object);
  v[r]=alc.levels[0];v[r+1]=alc.levels[2];v[r+2]=alc.aFloor.start;v[r+3]=alc.aFloor.down;v[r+4]=alc.aFloor.active;v[r+5]=alc.aFloor.idle;
  v[r+6]=timeGate.enabled&&timeGate.depth!==0?1:0;v[r+7]=b.order===8?1:0;
  // The 8th-order sections matter only while they are heard.
  const sections=[...b.standardHP,...b.standardLP,...(b.order===8||b.sharpBlend>0||!b.sharpRested?[...b.sharpHP,...b.sharpLP]:[])];
  kernelBiquads(this.filters,sections,true);
  this.kernel.run.output(this.input.byteOffset,reference?this.reference.byteOffset:0,128,v.byteOffset,this.filters.byteOffset,this.output.byteOffset,pre?this.pre.byteOffset:0);
  for(const [object,fields] of this.groups)fields.pull(object);
  sections.forEach((f,i)=>{f.z1=this.filters[7*i+5];f.z2=this.filters[7*i+6];});
  alc.levels[0]=v[r];alc.levels[1]=NaN;alc.levels[2]=v[r+1];
  out.set(this.output);if(pre)pre.set(this.pre);
  s.vadAge+=128;s.gateVadAge+=128;s.vadQuietSamples=0;s.vadInhibitGain=false;s.samples+=128;
 }
}

// All output metering, speech/classic RMS, peak control and final band limiting.
class OutputRmsProcessorCore extends AudioWorkletProcessor {
 constructor(){
  super();this.fs=sampleRate;this.alc=new SpeechAwareRMS(this.fs);this.bandLimit=new FinalAudioBandLimit(this.fs);
  this.lufs=new LufsTarget(this.fs);
  this.classicIn=1e-6;this.classicOut=1e-6;this.classicGain=1;
  this.aClassic=1-Math.exp(-1/(this.fs*.8));this.aClassicGain=1-Math.exp(-1/(this.fs*.35));
  this.limitGain=Math.pow(10,24/20);this.outputPower=1e-7;
  this.fixedOutput=false;this.timeGate=new SharedTimeGate(this.fs);this.manualGain=1;this.manualAlpha=1-Math.exp(-1/(this.fs*.02));
  this.match=true;this.mode='speech';this.gain=1;this.softLimitCount=0;this.samples=0;
  // Smooth graph creation/replacement; a separate fade-down happens before
  // engine restart. All ramps run per sample on the audio thread.
  this.fade=0;this.fadeTarget=1;this.fadeRate=1/(this.fs*.085);
  this.bypass=false;this.peakGain=1;
  // VAD is a non-blocking diagnostic/control tap, independent of DSP output.
  this.vadEnabled=false;this.vadScore=0;this.vadAge=this.fs;this.gateVadEnabled=false;this.gateVadProtected=false;this.gateVadAge=this.fs;
  this.vadGainGuard=false;this.vadQuietSamples=0;this.vadInhibitGain=false;
  this.vadSamples=new Float32Array(4800);this.vadFill=0;
  this.qso=null;this.kernel=OutputKernel.create(this);

  this.aPeakAttack=1-Math.exp(-1/(this.fs*.003));
  this.aPeakRelease=1-Math.exp(-1/(this.fs*.25));
  this.port.onmessage=e=>{const m=e.data;
   if(m.type==='fade'){
    this.fadeTarget=Math.max(0,Math.min(1,Number(m.target)||0));
    this.fadeRate=1/(this.fs*Math.max(.015,Math.min(.5,Number(m.ms||80)/1000)));
   }
   if(m.type==='reset_matching'){this.resetMatching();return;}
   if(m.type==='qso_evidence'){this.qso?.evidence(m.session,m.frames);return;}
   if(m.type==='qso_failed'){this.qso?.fail(m.session);return;}
   if(m.type==='vad_gate_decision'){if(this.gateVadEnabled){this.gateVadProtected=!!m.protected;this.gateVadAge=0;}return;}
   if(m.type==='vad_decision'){
    if(this.vadEnabled && Number.isFinite(m.fraction)){
     this.vadScore=Math.min(1,Math.max(0,m.fraction));this.vadAge=0;
    }
    return;
   }
   if(m.type==='settings'){
    if(typeof m.fixedOutput==='boolean'&&m.fixedOutput!==this.fixedOutput){this.fixedOutput=m.fixedOutput;this.timeGate.reset();this.resetMatching();}
    this.timeGate.configure(m);
    if(typeof m.gateVadEnabled==='boolean'&&m.gateVadEnabled!==this.gateVadEnabled){this.gateVadEnabled=m.gateVadEnabled;this.gateVadProtected=false;this.gateVadAge=this.fs;this.vadFill=0;}
    if(!this.fixedOutput){this.gateVadEnabled=false;this.gateVadProtected=false;}
    if(Object.prototype.hasOwnProperty.call(m,'qsoSession')){
     if(!this.fixedOutput&&typeof m.qsoSession==='string'&&m.qsoSession){if(!this.qso||this.qso.session!==m.qsoSession)this.qso=new QsoBufferedOutput(this.fs,m.qsoSession,(msg,transfer)=>this.port.postMessage(msg,transfer));}else this.qso=null;
    }
    if(typeof m.finalBandLimit==='boolean')this.bandLimit.enabled=m.finalBandLimit;
    if(Number.isFinite(m.finalBandHigh))this.bandLimit.target=Math.max(1200,Math.min(3900,m.finalBandHigh));
    if(Number.isFinite(m.finalBandLow))this.bandLimit.lowTarget=Math.max(80,Math.min(1800,m.finalBandLow));
    if(m.finalBandOrder===4||m.finalBandOrder===8)this.bandLimit.order=m.finalBandOrder;
    if(typeof m.match==='boolean')this.match=m.match;
    if(m.mode==='classic'||m.mode==='speech')this.mode=m.mode;
    if(typeof m.bypass==='boolean')this.bypass=m.bypass;
    if(typeof m.lufsTarget==='boolean')this.lufs.enabled=m.lufsTarget;
    if(typeof m.vadEnabled==='boolean' && m.vadEnabled!==this.vadEnabled){
      this.vadEnabled=m.vadEnabled;this.vadFill=0;this.vadScore=0;this.vadAge=this.fs;
      this.vadQuietSamples=0;this.vadInhibitGain=false;
    }
    if(typeof m.vadGainGuard==='boolean'){
      if(m.vadGainGuard!==this.vadGainGuard){this.vadQuietSamples=0;this.vadInhibitGain=false;}
      this.vadGainGuard=m.vadGainGuard;
    }
    if(Number.isFinite(m.gain))this.gain=Math.max(.2,Math.min(this.fixedOutput?8:4,m.gain));
    if(this.fixedOutput){this.qso=null;this.vadEnabled=false;this.vadGainGuard=false;}
    if(typeof m.audibleTargetEnabled==='boolean')this.alc.audibleTargetEnabled=m.audibleTargetEnabled;
    if(Number.isFinite(m.audibleTargetDb))this.alc.audibleTargetDb=Math.max(-36,Math.min(-18,m.audibleTargetDb));
    if(Number.isFinite(m.restoreTaperDb))this.alc.restoreTaperDb=Math.max(6,Math.min(36,m.restoreTaperDb));
    if(Number.isFinite(m.restoreFloor))this.alc.restoreFloor=Math.max(0,Math.min(.9,m.restoreFloor));
   }
  };
 }
 resetMatching(){
   this.alc.gain=1;this.alc.refPower=1e-7;this.alc.procPower=1e-7;
   this.alc.pauseGain=1;
   this.alc.trustedSpeech=false;this.alc.highEvidenceSamples=0;
   this.alc.quiet=0;this.alc.hang=0;this.alc.active=false;
   this.classicIn=1e-6;this.classicOut=1e-6;this.classicGain=1;
   this.peakGain=1;this.timeGate.reset();this.gateVadProtected=false;this.gateVadAge=this.fs;
  this.vadScore=0;this.vadAge=this.fs;this.vadFill=0;
  this.vadQuietSamples=0;this.vadInhibitGain=false;
 }
 advanceFade(){
  const direction=Math.sign(this.fadeTarget-this.fade);
  if(direction)this.fade=direction>0
    ?Math.min(this.fadeTarget,this.fade+this.fadeRate)
    :Math.max(this.fadeTarget,this.fade-this.fadeRate);
  return this.fade;
 }
 process(inputs,outputs){
  const input=inputs[0]||[];const out=outputs[0]?.[0];
  if(!out)return true;
  const sig=input[0],ref=input[1],pre=outputs[1]?.[0];
  this.bandLimit.prepareBlock();
  if(this.kernel&&this.fixedOutput&&out.length===128&&!this.gateVadEnabled&&!this.vadEnabled&&!this.lufs.enabled)this.kernel.run(sig,ref,out,pre);
  else for(let i=0;i<out.length;i++){
   // One invalid sample would stay in the filters below and silence every
   // later sample, whichever engine is selected.
   const x=sig&&Number.isFinite(sig[i])?sig[i]:0;const original=ref&&Number.isFinite(ref[i])?ref[i]:x;
   // Copy reference for an asynchronous HTTP VAD call on the MAIN thread.
   // No HTTP or model inference runs on the real-time audio thread.
   if((this.vadEnabled||this.gateVadEnabled)&&!this.qso){
    this.vadSamples[this.vadFill++]=this.gateVadEnabled?x:original;
    if(this.vadFill===4800){
      this.port.postMessage({type:'vad_audio',audio:this.vadSamples.buffer},[this.vadSamples.buffer]);
      this.vadSamples=new Float32Array(4800);this.vadFill=0;
    }
   }
   this.vadAge++;this.gateVadAge++;
   const vadFresh=this.vadEnabled && this.vadAge<this.fs*.45;
   const vadFraction=vadFresh?this.vadScore:0;
   // v7's speech persistence decays slowly; wait for sustained, very low
   // probability before inhibiting upward gain. Unknown/stale VAD never vetoes.
   // This decision only affects matching, NOT speaker muting or denoiser masks.
   if(this.vadGainGuard && vadFresh && this.vadScore<=.06)
     this.vadQuietSamples=Math.min(this.fs*10,this.vadQuietSamples+1);
   else this.vadQuietSamples=0;
   this.vadInhibitGain=this.vadQuietSamples>=this.fs*.70;
   let y;
   if(this.fixedOutput){
    this.alc.step(original,original,x,false,false,0,false);
    y=this.bypass?x:this.timeGate.tick(x,this.gateVadEnabled&&this.gateVadProtected&&this.gateVadAge<this.fs*.45);
   }else if(this.qso){
    // QSO owns gain and pause control; never stack legacy RMS/LUFS gain.
    this.alc.step(original,original,x,false,false,0,false);
    y=this.qso.tick(x,original,this.lufs.enabled&&!this.bypass);
   }else if(this.mode==='classic'){
    // Keep a common speech state for activity metering, but no pause hold in Classic.
    this.alc.step(original,original,x,false,false,vadFraction);
    this.classicIn+=(original*original-this.classicIn)*this.aClassic;
    this.classicOut+=(x*x-this.classicOut)*this.aClassic;
    let target=this.match?Math.sqrt(Math.max(this.classicIn,1e-12)/Math.max(this.classicOut,1e-12)):1;
    target=Math.max(1/this.limitGain,Math.min(this.limitGain,target));
    if(this.classicIn<1e-7)target=1;
    this.classicGain+=(target-this.classicGain)*this.aClassicGain;
    y=x*this.classicGain;
   }else{
    y=this.alc.step(original,original,x,this.match&&!this.bypass,false,vadFraction,this.vadInhibitGain);
   }
   // In bypass, deliver the shared receiver reference without neural gain,
   // so A/B comparison cannot inherit a large boost from an earlier model.
   if(this.bypass&&!this.qso)y=x;
   // Measurement-only output, before any output amplification or limiting.
   if(pre)pre[i]=this.fixedOutput?y:x;
   this.manualGain+=(this.gain-this.manualGain)*this.manualAlpha;
   y*=this.fixedOutput?this.manualGain:this.gain;
   y*=this.advanceFade();
   // Loudness normalisation sits between the RMS match and the peak guard; the
   // gain follows the previous 3 s of final output, measured below, and only
   // rises while the detector says there is speech.
   // In CNN-GRU mode, stale/negative evidence freezes loudness adaptation.
   // Legacy modes retain their original behaviour until the aligned QSO path is ready.
   const trustedSpeech=this.vadGainGuard ? (vadFresh && this.vadScore>=.35 && !this.vadInhibitGain) : null;
   if(!this.fixedOutput&&!this.qso)y*=this.lufs.gainNow(trustedSpeech===null?(vadFraction>.2||this.alc.active):trustedSpeech,this.vadGainGuard);
   // Slow peak-envelope release, rapid attack. The soft knee handles any
   // peaks arriving faster than the 3 ms envelope (no look-ahead latency).
   const demand=Math.abs(y);
   const peakTarget=demand>.87?.87/demand:1;
   const aPeak=peakTarget<this.peakGain?this.aPeakAttack:this.aPeakRelease;
   this.peakGain+=(peakTarget-this.peakGain)*aPeak;
   y*=this.peakGain;
   if(Math.abs(y)>.82)this.softLimitCount++; // soft limiting, NOT clipped samples
   const filtered=this.bandLimit.tick(this.alc.finalize(y));
   // Causal Butterworth sections can overshoot a limited waveform by a few
   // percent. Preserve FINAL sample safety, with a continuous soft knee,
   // rather than letting the audio device hard-clip samples above full scale.
   // This rare final guard can introduce weak harmonics during large peaks.
   const ap=Math.abs(filtered);
   out[i]=ap>.90?Math.sign(filtered)*(.90+.084*(1-Math.exp(-(ap-.90)/.084))):filtered;
   // Loudness is measured on the sample the listener actually receives.
   if(!this.qso)this.lufs.measure(out[i],vadFraction,trustedSpeech);
   // Meter the *actual* samples sent to the browser output after all guards.
   this.alc.levels[2]+=((out[i]*out[i])-this.alc.levels[2])*this.alc.aOutput;
   this.samples++;
  }
  if(this.samples%(this.fs/2)<out.length){
   this.port.postMessage({type:'meter',...(this.qso?this.qso.diagnostics():{qso_active:false,qso_delay_ms:0}),rms_speaker_db:this.alc.db(2),
    fixed_output:this.fixedOutput,manual_gain_db:20*Math.log10(Math.max(this.manualGain,1e-8)),gate_attenuation_db:this.fixedOutput&&!this.bypass?this.timeGate.db():0,
    rms_gain_db:this.fixedOutput?0:this.qso?20*Math.log10(Math.max(this.qso.currentGain,1e-8)):this.mode==='classic'?20*Math.log10(Math.max(1e-8,this.classicGain)):this.alc.gainDb(),
    rms_mode:this.mode,speech_active:this.alc.active,vad_enabled:this.vadEnabled,vad_gain_inhibit:this.mode==='speech'&&this.vadInhibitGain,vad_quiet_ms:Math.round(1000*this.vadQuietSamples/this.fs),vad_fraction:this.vadEnabled?this.vadScore:null,vad_age_ms:this.vadAge*1000/this.fs,matching_target_db:this.alc.targetDb,lufs_db:this.lufs.db(),lufs_fast_db:this.lufs.fastDb(),lufs_gain_db:this.fixedOutput?0:this.lufs.gainDb(),lufs_target_db:this.lufs.targetDb,
    modulation_db:Math.round(this.alc.modulationDb*10)/10,peak_guard_db:Math.round(200*Math.log10(this.peakGain))/10,pause_attenuation_db:this.fixedOutput?(!this.bypass?this.timeGate.db():0):this.mode==='speech'?this.alc.pauseAttenuationDb:0,snr_proxy_db:this.alc.snrProxy,suppression_db:Math.round(this.alc.suppressionDb*10)/10,limited_samples:this.softLimitCount,clipped_samples:0});
  }
  return true;
 }
}

