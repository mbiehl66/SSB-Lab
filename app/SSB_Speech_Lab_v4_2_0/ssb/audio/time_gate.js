// Shared causal receive time gate. Input is post wet/dry blend, before manual gain.
// No lookahead or sample delay; three dB detector hysteresis.
class SharedTimeGate {
 constructor(fs){
  this.fs=fs;this.enabled=false;this.threshold=-45;this.depth=6;this.hold=150;this.release=450;
  this.up=1-Math.exp(-1/(fs*.006));this.down=1-Math.exp(-1/(fs*.035));this.openAlpha=1-Math.exp(-1/(fs*.003));
  this.configure({});this.reset();
 }
 reset(){this.power=0;this.gain=1;this.opened=true;this.count=0;}
 configure(p){
  const enabled=typeof p.gateEnabled==='boolean'?p.gateEnabled:this.enabled;
  const limit=(v,old,lo,hi)=>Number.isFinite(v)?Math.max(lo,Math.min(hi,v)):old;
  this.threshold=limit(p.gateThreshold,this.threshold,-65,-10);this.depth=limit(p.gateDepth,this.depth,0,40);
  this.hold=limit(p.gateHold,this.hold,0,240);this.release=limit(p.gateRelease,this.release,20,1000);
  if(enabled!==this.enabled)this.reset();this.enabled=enabled;
  this.th=10**(this.threshold/20);this.close=this.th*10**(-3/20);this.floor=10**(-this.depth/20);
  this.holdSamples=Math.round(this.hold*this.fs/1000);this.closeAlpha=1-Math.exp(-1/(this.fs*this.release/1000));
 }
 tick(x,protect=false){
  if(!this.enabled||this.depth===0)return x;
  const p=x*x;this.power+=(p-this.power)*(p>this.power?this.up:this.down);
  const env=Math.sqrt(Math.max(this.power,1e-14));
  if(env>=this.th){this.opened=true;this.count=0;}
  else if(this.opened){if(env<this.close){if(++this.count>this.holdSamples)this.opened=false;}else this.count=0;}
  const target=(protect||this.opened)?1:this.floor;
  this.gain+=(target-this.gain)*(target>this.gain?this.openAlpha:this.closeAlpha);
  return x*this.gain;
 }
 db(){return this.enabled?-20*Math.log10(Math.max(this.gain,1e-8)):0;}
}
