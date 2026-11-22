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
    let a=x,i=x;
    for(const f of this.af)a=f.tick(a);
    for(const f of this.ih)i=f.tick(i);
    for(const f of this.il)i=f.tick(i);
    this.afEnergy+=this.smoothing*(a*a-this.afEnergy);
    this.ifEnergy+=this.smoothing*(i*i-this.ifEnergy);
    this.samples++;
    if(this.samples-this.updateAt < Math.round(this.fs*.10)) return null;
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
      else if(this.samples>=Math.round(this.fs*.75) && !loud){this.mode='af';changed=true;}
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
    this.detect.manual='if';this.detect.mode='if';
    const qs6=[0.51763809,0.70710678,1.93185165];
    const qs4=[0.5411961001,1.3065629649];
    // After 12 kHz mixing, reject the 24 kHz image before producing baseband.
    this.baseLP=qs6.map(q=>new IfAutoBiquad(this.fs,'lp',3400,q));
    this.baseHP=qs4.map(q=>new IfAutoBiquad(this.fs,'hp',165,q));
    this.clock=0;this.state='detecting';this.mix=0;this.outputPeak=0;
    // Carrier is estimated by the host from the raw USB spectrum (300-2700 Hz
    // audio window search); 12 kHz is only the initial guess.
    this.carrier=12000;this.phase=0;this.omega=2*Math.PI*this.carrier/this.fs;
    this.side='usb';
    // 3 kHz above IF in USB; 3 kHz below IF in LSB.
    this.setSideFilters();
    this.port.onmessage=e=>{
      const d=e.data;
      if(d?.type==='reset'){this.detect=new IfAutoClassifier(this.fs);this.state='detecting';this.mix=0;}
      else if(d?.type==='carrier'&&Number.isFinite(d.hz)){
        const hz=Math.max(8000,Math.min(15500,d.hz));
        if(Math.abs(hz-this.carrier)>0.5){
          this.carrier=hz;this.omega=2*Math.PI*this.carrier/this.fs;
          this.setSideFilters();
        }
      }
      else if(d?.type==='sideband'&&['usb','lsb','auto'].includes(d.side)){this.side=d.side==='auto'?'usb':d.side;}
      else if(d?.type==='mode'&&['auto','if','af'].includes(d.mode)){
        this.detect.manual=d.mode==='auto'?null:d.mode;
        if(d.mode!=='auto')this.detect.mode=d.mode;
      }
    };
  }
  setSideFilters(){
    this.usbFilter=new IfSideFilter(this.fs,this.carrier,this.carrier+3000);
    this.lsbFilter=new IfSideFilter(this.fs,this.carrier-3000,this.carrier);
  }
  process(inputs,outputs){
    const input=inputs[0]?.[0],output=outputs[0]?.[0];
    if(!output)return true;
    // Numerically controlled oscillator at the tracked IF carrier.
    for(let n=0;n<output.length;n++){
      const x=input?input[n]:0;
      const state=this.detect.step(x);
      if(state && (state.changed || this.detect.samples%24000<128)){
        this.port.postMessage({type:'input-mode',mode:state.mode,confidenceDb:+state.db.toFixed(1),present:state.signalPresent,carrierHz:+this.carrier.toFixed(0)});
      }
      this.phase+=this.omega;
      if(this.phase>2*Math.PI)this.phase-=2*Math.PI;
      let bb;
      if(this.side==='usb'||this.side==='lsb'){
        const xf=this.side==='usb'?this.usbFilter.tick(x):this.lsbFilter.tick(x);
        bb=xf*(2*Math.cos(this.phase));
      }else{
        bb=x*(2*Math.cos(this.phase));
      }
      for(const f of this.baseLP)bb=f.tick(bb);
      for(const f of this.baseHP)bb=f.tick(bb);
      // For AF, preserve original samples exactly; for IF, output decoded AF.
      // Crossfade over 15ms to avoid clicks if radio's USB output setting changes.
      const target=this.detect.mode==='if'?1:0;
      this.mix+=(target-this.mix)*(1-Math.exp(-1/(this.fs*.015)));
      const amp=this.detect.mode==='detecting'?0:1;
      output[n]=amp*((1-this.mix)*x+this.mix*bb);
    }
    return true;
  }
}
registerProcessor('ssb-if-auto', SsbIfAuto);
if(typeof module!=='undefined')module.exports={IfAutoBiquad,IfAutoClassifier,SsbIfAuto};

}
