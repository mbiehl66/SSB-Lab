/* Exercise the actual front-end AudioWorklet with a single CW tone.
 * Digital speaker monitoring must preserve the radio bandpass/blanker/notch
 * independently from the unfiltered CW decoder input. */
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,
 '../app/SSB_Speech_Lab_v4_2_0/worklets/front_end_worklet.js'),'utf8');
let Proc;
vm.runInNewContext(code,{
 sampleRate:48000,AudioWorkletProcessor:class {
  constructor(){this.port={postMessage(){},onmessage:null};}
 },
 registerProcessor(name,klass){assert.equal(name,'ssb-front-end');Proc=klass;}
});
assert.ok(Proc);
function rmsAt(freq,low,high,sharp=true){
 const p=new Proc();
 p.port.onmessage({data:{type:'parameters',params:{
  enable_bandpass:true,enable_blanker:false,enable_notch:false,
  band_low:low,band_high:high,band_order:sharp?8:4
 }}});
 let sum=0,count=0;
 for(let start=0;start<24000;start+=128){
  const input=new Float32Array(128),out=new Float32Array(128);
  for(let k=0;k<128;k++)
   input[k]=0.3*Math.sin(2*Math.PI*freq*(start+k)/48000);
  p.process([[input]],[[out]]);
  if(start>7000)for(const x of out){sum+=x*x;count++;}
 }
 return Math.sqrt(sum/count);
}
test('CW 700 Hz passes a 600–800 Hz bandpass, 1700 Hz is rejected',()=>{
 const wanted=rmsAt(700,600,800),other=rmsAt(1700,600,800);
 assert.ok(wanted>.06,'wanted CW tone lost through front-end');
 assert.ok(other<wanted*.05,'out-of-band CW tone was not attenuated');
});
test('moving audio passband from 700 to 1700 Hz really changes monitored audio',()=>{
 const a700=rmsAt(700,600,800),b700=rmsAt(700,1600,1800);
 const a1700=rmsAt(1700,600,800),b1700=rmsAt(1700,1600,1800);
 assert.ok(a700>b700*20);
 assert.ok(b1700>a1700*10);
});
test('wide speech passband passes two separated CW frequencies',()=>{
 const a=rmsAt(650,80,3000,false),b=rmsAt(1250,80,3000,false);
 assert.ok(a>.09&&b>.09,'wide receiver passband should pass both stations');
});
