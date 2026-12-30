{
/* IC-7300 receive-only USB AF / real 12 kHz IF automatic decoder.
 * Runs before conventional DSP, neural monitoring and the spectrum analyser.
 * No audio buffering: detection is a short *learning* interval, not a delay line.
 * AudioWorklet runs at 48 kHz; browser MediaStreamSource is automatically
 * resampled by AudioContext. Does not accept complex/IQ IF or arbitrary IFs.
 */
'use strict';
class IfAutoBiquad {
  constructor(fs,type,frequency,q){
    const w=2*Math.PI*frequency/fs, c=Math.cos(w), sn=Math.sin(w), a=sn/(2*q), inv=1/(1+a);
    this.b0=((type==='lp'?(1-c):(1+c))*0.5)*inv;
    this.b1=(type==='lp'?(1-c):-(1+c))*inv;
    this.b2=this.b0;this.a1=-2*c*inv;this.a2=(1-a)*inv;
    this.z1=0;this.z2=0;
  }
  tick(x){const y=this.b0*x+this.z1;this.z1=this.b1*x-this.a1*y+this.z2;this.z2=this.b2*x-this.a2*y;return y;}
}
class IfAutoClassifier {
  constructor(fs){
    this.fs=fs;
    // Parallel *measurement* filters, not applied to AF playback.
    // IF detector covers 8.5-15.5 kHz, AF detector covers DC-4 kHz.
    const qs=[0.5411961001,1.3065629649];
    this.af=qs.map(q=>new IfAutoBiquad(fs,'lp',4000,q));
    this.ih=qs.map(q=>new IfAutoBiquad(fs,'hp',8400,q));
    this.il=qs.map(q=>new IfAutoBiquad(fs,'lp',15800,q));
    this.afEnergy=0;this.ifEnergy=0;this.samples=0;
    this.mode='detecting';this.db=0;this.votes=0;this.proposed='';this.updateAt=0;this.manual=null;
    this.smoothing=1-Math.exp(-1/(fs*.09));
  }
  step(x){
    const [a1,a2]=this.af,[h1,h2]=this.ih,[l1,l2]=this.il;
    const a=a2.tick(a1.tick(x)),i=l2.tick(l1.tick(h2.tick(h1.tick(x))));
    this.afEnergy+=this.smoothing*(a*a-this.afEnergy);
    this.ifEnergy+=this.smoothing*(i*i-this.ifEnergy);
    this.samples++;
    if(this.samples-this.updateAt < Math.round(this.fs*.10)) return null;
    return this.decide();
  }
  decide(){
    this.updateAt=this.samples;
    this.db=10*Math.log10(Math.max(this.ifEnergy,1e-16)/Math.max(this.afEnergy,1e-16));
    if(this.manual){this.mode=this.manual;return {mode:this.mode,db:this.db,changed:false,signalPresent:true};}
    const loud=Math.max(this.ifEnergy,this.afEnergy)>1e-11; // ~ -110 dBFS in power
    const proposed= !loud?null : this.db>13?'if':this.db < -13?'af':null;
    if(proposed && proposed===this.proposed)this.votes++;
    else {this.proposed=proposed;this.votes=proposed?1:0;}
    let changed=false;
    if(this.mode==='detecting'){
      if(this.votes>=2){this.mode=proposed;changed=true;}
      else if(this.samples>=Math.round(this.fs*.75)){this.mode='af';changed=true;}
    }else if(proposed && proposed!==this.mode && this.votes>=7 && Math.abs(this.db)>18){
      this.mode=proposed;changed=true;
    }
    return {mode:this.mode,db:this.db,changed,signalPresent:loud};
  }
}
class IfSideFilter {
  constructor(fs,lo,hi,n=255){
    this.n=n;this.i=0;this.buf=new Float32Array(n);this.h=new Float32Array(n);
    const mid=(n-1)/2;
    for(let k=0;k<n;k++){
      const m=k-mid,w=0.54-0.46*Math.cos(2*Math.PI*k/(n-1));
      const v=m===0?2*(hi-lo)/fs:(Math.sin(2*Math.PI*hi*m/fs)-Math.sin(2*Math.PI*lo*m/fs))/(Math.PI*m);
      this.h[k]=v*w;
    }
  }
  tick(x){
    const n=this.n,buf=this.buf,h=this.h;
    buf[this.i]=x;
    let idx=this.i,y=0;
    for(let k=0;k<n;k++){y+=h[k]*buf[idx];idx=idx===0?n-1:idx-1;}
    this.i=this.i+1===n?0:this.i+1;
    return y;
  }
}
class SsbIfAuto extends AudioWorkletProcessor {
  constructor(){
    super();
    if(sampleRate!==48000)throw Error('SSB IF decoder requires 48 kHz AudioContext');
    this.fs=sampleRate;this.detect=new IfAutoClassifier(this.fs);
    const qs6=[0.51763809,0.70710678,1.93185165];
    const qs4=[0.5411961001,1.3065629649];
    // After 12 kHz mixing, reject the 24 kHz image before producing baseband.
    this.baseLP=qs6.map(q=>new IfAutoBiquad(this.fs,'lp',3400,q));
    this.baseHP=qs4.map(q=>new IfAutoBiquad(this.fs,'hp',165,q));
    // Input history: starts the IF filters settled when IF audio appears.
    this.history=new Float32Array(2048);this.historyAt=0;this.decoding=false;
    this.mixAlpha=1-Math.exp(-1/(this.fs*.015));
    this.clock=0;this.state='detecting';this.mix=0;this.outputPeak=0;
    // Carrier is estimated by the host from the raw USB spectrum (300-2700 Hz
    // audio window search); 12 kHz is only the initial guess.
    this.carrier=12000;this.phase=0;this.omega=2*Math.PI*this.carrier/this.fs;
    this.side='usb';
    this.usbFilter=new IfSideFilter(this.fs,12300,16000);
    this.lsbFilter=new IfSideFilter(this.fs,8000,11700);
    this.kernel=typeof Kernel==='function'?Kernel.create(2):null;
    if(this.kernel)this.prepareKernel();
    this.port.onmessage=e=>{
      const d=e.data;
      if(d?.type==='stop'){this.stopped=true;return;}
      if(d?.type==='reset'){this.detect=new IfAutoClassifier(this.fs);this.state='detecting';this.mix=0;if(this.kernel)this.values[5]=0;}
      else if(d?.type==='carrier'&&Number.isFinite(d.hz)){this.carrier=Math.max(8000,Math.min(16000,d.hz));this.omega=2*Math.PI*this.carrier/this.fs;}
      else if(d?.type==='sideband'&&['usb','lsb','auto'].includes(d.side)){this.side=d.side==='auto'?'usb':d.side;}
      else if(d?.type==='mode'&&['auto','if','af'].includes(d.mode)){
        if(d.mode==='auto'){
          if(this.detect.manual)this.detect=new IfAutoClassifier(this.fs);
        }else{
          this.detect.manual=d.mode;
          this.detect.mode=d.mode;
        }
      }
    };
  }
  // One sample of decoded IF audio.
  advancePhase(){this.phase+=this.omega;if(this.phase>2*Math.PI)this.phase-=2*Math.PI;}
  demodulate(x){
    this.advancePhase();
    let bb=this.side==='usb'?this.usbFilter.tick(x):this.side==='lsb'?this.lsbFilter.tick(x):x;
    bb*=2*Math.cos(this.phase);
    for(const f of this.baseLP)bb=f.tick(bb);
    for(const f of this.baseHP)bb=f.tick(bb);
    return bb;
  }
  startDecoding(){
    for(const f of [...this.baseLP,...this.baseHP])f.z1=f.z2=0;
    this.phase=(this.phase-2048*this.omega)%(2*Math.PI);
    for(let k=0;k<2048;k++)this.demodulate(this.history[(this.historyAt+k)&2047]);
    this.decoding=true;
  }
  // Order in kernel.c: afEnergy, ifEnergy, smoothing, phase, omega, mix, mixAlpha,
  // target, amp, decoding, side, at, filterAt, then the filters and buffers.
  prepareKernel(){
    const v=this.values=this.kernel.array('if',Float64Array,13+7*11+255*2+1024);
    v[2]=this.detect.smoothing;v[6]=this.mixAlpha;
    kernelBiquads(v.subarray(13+42),[...this.baseLP,...this.baseHP]);
    const fir=new Float32Array(v.buffer,v.byteOffset+8*90,510);fir.set(this.usbFilter.h);fir.set(this.lsbFilter.h,255);
    this.blockIn=this.kernel.array('in',Float32Array,128);this.blockOut=this.kernel.array('out',Float32Array,128);
  }
  processKernel(input,output){
    const v=this.values,n=output.length,{if_classify,if_decode}=this.kernel.run,every=Math.round(this.fs*.10);
    if(input)this.blockIn.set(input);else this.blockIn.fill(0);
    if(this.loaded!==this.detect){this.loaded=this.detect;v[0]=v[1]=0;v.fill(0,13,55);kernelBiquads(v.subarray(13),[...this.detect.af,...this.detect.ih,...this.detect.il]);}
    v[4]=this.omega;v[10]=this.side==='usb'?0:1;
    let decoded=0;
    const decode=to=>{
      if(to<=decoded)return;
      v[7]=this.detect.mode==='if'?1:0;v[8]=this.detect.mode==='detecting'?0:1;
      if_decode(this.blockIn.byteOffset+4*decoded,this.blockOut.byteOffset+4*decoded,to-decoded,v.byteOffset);decoded=to;
    };
    for(let at=0;at<n;){
      const d=this.detect,count=Math.min(n-at,Math.max(1,every-(d.samples-d.updateAt)));
      if_classify(this.blockIn.byteOffset+4*at,count,v.byteOffset);at+=count;d.samples+=count;
      if(d.samples-d.updateAt<every)continue;
      decode(at-1); // the decision applies from this sample on
      d.afEnergy=v[0];d.ifEnergy=v[1];this.report(d.decide());
    }
    decode(n);this.mix=v[5];output.set(this.blockOut);
  }
  report(state){
    if(state && (state.changed || this.detect.samples%24000<128))
      this.port.postMessage({type:'input-mode',mode:state.mode,confidenceDb:+state.db.toFixed(1),present:state.signalPresent,carrierHz:+this.carrier.toFixed(0)});
  }
  process(inputs,outputs){
    if(this.stopped)return false; // otherwise it would run until the page's audio closes
    const input=inputs[0]?.[0],output=outputs[0]?.[0];
    if(!output)return true;
    if(this.kernel&&output.length===128){this.processKernel(input,output);return true;}
    for(let n=0;n<output.length;n++){
      const x=input?input[n]:0;
      this.report(this.detect.step(x));
      // For AF, preserve original samples exactly; for IF, output decoded AF.
      // Crossfade over 15ms to avoid clicks if radio's USB output setting changes.
      const target=this.detect.mode==='if'?1:0;
      this.mix+=(target-this.mix)*this.mixAlpha;
      // Normal audio needs no decoding, which is the costly part of this stage.
      if(!target&&this.mix<1e-7){this.mix=0;this.decoding=false;}
      else if(!this.decoding)this.startDecoding();
      let bb=0;
      if(this.decoding)bb=this.demodulate(x);else this.advancePhase();
      this.history[this.historyAt]=x;this.historyAt=(this.historyAt+1)&2047;
      const amp=this.detect.mode==='detecting'?0:1;
      output[n]=amp*((1-this.mix)*x+this.mix*bb);
    }
    return true;
  }
}
registerProcessor('ssb-if-auto', SsbIfAuto);
if(typeof module!=='undefined')module.exports={IfAutoBiquad,IfAutoClassifier,SsbIfAuto};

}
