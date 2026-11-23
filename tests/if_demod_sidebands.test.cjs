/* IF regression: 3 kHz below 12 kHz in LSB, above in USB.
 * The real AudioWorklet runs here, not a reimplementation of its filtering.
 */
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,
 '../app/SSB_Speech_Lab_v4_2_0/ssb/radio/ic7300/if_demod_worklet.js'),'utf8');
let Receiver=null;
const globals={
 sampleRate:48000,AudioWorkletProcessor:class{
  constructor(){this.port={onmessage:null,postMessage() {}};}
 },registerProcessor(name,klass){assert.equal(name,'ssb-if-auto');Receiver=klass;},
 module:{exports:{}}
};
vm.runInNewContext(source,globals);
assert.ok(Receiver,'audio-worklet registration missing');

function render(freq,side,ifCentre=12000){
 const d=new Receiver();
 d.port.onmessage({data:{type:'carrier',hz:ifCentre}});
 d.port.onmessage({data:{type:'sideband',side}});
 d.port.onmessage({data:{type:'mode',mode:'if'}});
 d.detect.mode='if';
 d.mix=1;
 const samples=48000/2;
 let sum=0,count=0;
 for(let start=0;start<samples;start+=128){
  const input=new Float32Array(128);
  const output=new Float32Array(128);
  for(let k=0;k<128;k++)input[k]=0.6*Math.cos(2*Math.PI*freq*(start+k)/48000);
  d.process([[input]],[[output]]);
  if(start>4800)for(const y of output){sum+=y*y;count++;}
 }
 return Math.sqrt(sum/Math.max(1,count));
}
test('USB passes 12-15 kHz while rejecting 9-12 kHz',()=>{
 const target=render(12700,'usb');
 const wrong=render(11300,'usb');
 assert.ok(target>0.1,'expected 12.7 kHz to demodulate as 700 Hz USB');
 assert.ok(target>wrong*5,'upper and lower IF sides are insufficiently separated');
});
test('LSB passes 9-12 kHz while rejecting 12-15 kHz',()=>{
 const target=render(11300,'lsb');
 const wrong=render(12700,'lsb');
 assert.ok(target>0.1,'expected 11.3 kHz to demodulate as 700 Hz LSB');
 assert.ok(target>wrong*5,'wrong sideband is leaking into LSB');
});
test('3 kHz LSB edge is referenced to carrier, not an arbitrary 8 kHz cutoff',()=>{
 const inside=render(9500,'lsb');
 const outside=render(8500,'lsb');
 assert.ok(inside>0.07,'2.5 kHz below IF should be audible');
 assert.ok(inside>outside*3,'3.5 kHz below IF must be attenuated');
});
test('IF frequency adjustment retunes both sideband passbands',()=>{
 const lsb=render(13300,'lsb',14000);
 const usb=render(14700,'usb',14000);
 const wrong=render(14700,'lsb',14000);
 assert.ok(lsb>0.1 && usb>0.1,'new 14 kHz centre must remain audible');
 assert.ok(lsb>wrong*5 && usb>wrong*5,'retuned sideband isolation');
});

test('one running IF receiver recovers audio after USB-to-LSB transition',()=>{
 const d=new Receiver();
 d.port.onmessage({data:{type:'mode',mode:'if'}});
 d.detect.mode='if';d.mix=1;
 function segment(freq,side){
  d.port.onmessage({data:{type:'sideband',side}});
  let sum=0,n=0;
  for(let start=0;start<48000/3;start+=128){
   const input=new Float32Array(128),output=new Float32Array(128);
   for(let k=0;k<128;k++)input[k]=0.6*Math.cos(2*Math.PI*freq*(start+k)/48000);
   d.process([[input]],[[output]]);
   if(start>4800)for(const y of output){sum+=y*y;n++;}
  }
  return Math.sqrt(sum/n);
 }
 const before=segment(12700,'usb');
 const after=segment(11300,'lsb');
 assert.ok(before>0.1,'USB reception was silent before switching');
 assert.ok(after>0.1,'LSB reception became silent when switching mode');
});

test('an unkeyed single IF carrier demodulates as one clean audio line',()=>{
 const d=new Receiver();
 d.port.onmessage({data:{type:'carrier',hz:12000}});
 d.port.onmessage({data:{type:'sideband',side:'usb'}});
 d.port.onmessage({data:{type:'mode',mode:'if'}});
 d.detect.mode='if';d.mix=1;
 const samples=new Float32Array(48000);
 for(let start=0;start<48000;start+=128){
  const input=new Float32Array(128),output=new Float32Array(128);
  for(let k=0;k<128;k++)input[k]=.25*Math.cos(2*Math.PI*12700*(start+k)/48000);
  d.process([[input]],[[output]]);
  samples.set(output,start);
 }
 // Analyse the last quarter-second: integer cycles of 700, 680, 720, 1400,
 // 2100 Hz. That avoids leakage from the demodulator's starting transient.
 const tail=samples.subarray(36000);
 function magnitude(hz){
  let real=0,imag=0;
  for(let i=0;i<tail.length;i++){
   const a=2*Math.PI*hz*i/48000;
   real+=tail[i]*Math.cos(a);imag-=tail[i]*Math.sin(a);
  }
  return 2*Math.hypot(real,imag)/tail.length;
 }
 const fundamental=magnitude(700);
 assert.ok(fundamental>0.05,'CW fundamental must pass the IF demodulator');
 for(const hz of [680,720,1400,2100]){
  assert.ok(magnitude(hz)<fundamental*.035,
    hz+' Hz spurious spectral line exceeds -29 dBc relative to CW');
 }
});
