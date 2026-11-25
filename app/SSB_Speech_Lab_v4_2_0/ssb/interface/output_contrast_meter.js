'use strict';
// Output speech/background contrast: no input meter, enhancement or VAD dependency.
class OutputContrastMeter{
 constructor(Meter){this.Meter=Meter;this.reset();}
 reset(){this.key=null;this.meter=new this.Meter(250);this.settleUntil=-Infinity;}
 observe(db,hz,low,high,now,key,settleMs=500){
  if(!Number.isFinite(now)||!db){this.reset();return {snr:null,backgroundDb:null,state:'no output'};}
  if(key!==this.key){this.reset();this.key=key;this.settleUntil=now+Math.max(0,Math.min(5000,settleMs));}
  if(now<this.settleUntil)return {snr:null,backgroundDb:null,state:'filter change · settling'};
  const r=this.meter.observe(db,hz,low,high,now);
  // Positive-frequency power, Web Audio periodic Blackman window. This is
  // an approximate calibrated in-band background RMS, not a residual
  // noise measurement during speech. No raw-input or VAD dependency.
  const ref=this.meter.ref;
  const backgroundDb=ref&&Number.isFinite(ref.power)&&ref.power>0?10*Math.log10(2*ref.power/.3046):null;
  const shown='displaySnr' in r?r.displaySnr:r.snr;
  return {snr:Number.isFinite(shown)?shown:null,backgroundDb,state:Number.isFinite(shown)?'speech/background contrast (250 ms EWMA)':r.state};
 }
}
if(typeof module!=='undefined'&&module.exports)module.exports=OutputContrastMeter;
if(typeof window!=='undefined')window.OutputContrastMeter=OutputContrastMeter;
