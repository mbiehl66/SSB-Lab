'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const root=path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0');
const source=fs.readFileSync(path.join(root,'worklets/live_worklet.js'),'utf8');
const ui=fs.readFileSync(path.join(root,'ssb/interface/interface.html'),'utf8');
let Processor;
vm.runInNewContext(source,{sampleRate:48000,AudioWorkletProcessor:class{constructor(){this.port={postMessage:m=>{this.lastMeter=m;}};}},registerProcessor:(name,cls)=>{Processor=cls;}});

function make({enabled=true,lowLatency=false,strength=.7,adaptiveWideNoise=false}={}){
 const node=new Processor();
 node.onMessage({type:'parameters',params:{enable_blanker:false,enable_bandpass:false,enable_notch:false,enable_nr:true,
  low_latency:lowLatency,adaptive_wide_noise:adaptiveWideNoise,chain_order:['spectral'],
  chain_enabled:{spectral:enabled,mask:false,multi:false},chain_strength:{spectral:strength,mask:0,multi:0}}});
 return node;
}
function noiseRun(enabled,lowLatency=false,adaptiveWideNoise=false){
 const node=make({enabled,lowLatency,adaptiveWideNoise}),fs=48000;
 let seed=71,referenceEnergy=0,outputEnergy=0,count=0;
 const random=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296-.5;};
 for(let start=0;start<5*fs;start+=128){
  const input=Float32Array.from({length:128},()=>.03*random()),output=new Float32Array(128),reference=new Float32Array(128);
  node.process([[input]],[[output,reference]]);
  if(start>=3*fs)for(let i=0;i<128;i++){outputEnergy+=output[i]**2;referenceEnergy+=reference[i]**2;count++;}
 }
 assert.ok(count>0);
 return {node,attenuationDb:10*Math.log10(referenceEnergy/outputEnergy)};
}
function toneRetention(lowLatency=false){
 const node=make({lowLatency,strength:.65,adaptiveWideNoise:true}),fs=48000,frequency=750;
 let seed=71,elapsed=0,signal=0,signalCos=0,reference=0,referenceCos=0;
 const random=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296-.5;};
 for(let start=0;start<5*fs;start+=128){
  const input=new Float32Array(128);
  for(let i=0;i<input.length;i++,elapsed++)input[i]=.03*random()+(elapsed>=2*fs?.03*Math.sin(2*Math.PI*frequency*elapsed/fs):0);
  const a=new Float32Array(128),b=new Float32Array(128);node.process([[input]],[[a,b]]);
  if(start>=3*fs)for(let i=0;i<128;i++){
   const phase=2*Math.PI*frequency*(elapsed-128+i)/fs,s=Math.sin(phase),c=Math.cos(phase);
   signal+=a[i]*s;signalCos+=a[i]*c;reference+=b[i]*s;referenceCos+=b[i]*c;
  }
 }
 // Both channels use the same phase projection. A fixed output latency only
 // rotates the sine/cosine pair and does not affect the fitted amplitude.
 const n=2*fs,outputAmplitude=2*Math.hypot(signal,signalCos)/n,referenceAmplitude=2*Math.hypot(reference,referenceCos)/n;
 return {node,ratio:outputAmplitude/referenceAmplitude};
}

test('soft spectral stage is active in regular and low-latency worklets',()=>{
 const normalOff=noiseRun(false,false,true),normalOn=noiseRun(true,false,true);
 const fastOff=noiseRun(false,true,true),fastOn=noiseRun(true,true,true);
 const normalDefault=noiseRun(true,false,false),fastDefault=noiseRun(true,true,false);
 assert.ok(normalOff.attenuationDb<.05);
 assert.ok(fastOff.attenuationDb<.05);
 assert.ok(normalDefault.attenuationDb>.2,`regular default attenuation ${normalDefault.attenuationDb.toFixed(2)} dB`);
 assert.ok(fastDefault.attenuationDb>.5,`low-latency default attenuation ${fastDefault.attenuationDb.toFixed(2)} dB`);
 assert.ok(normalOn.attenuationDb>2,`regular attenuation ${normalOn.attenuationDb.toFixed(2)} dB`);
 assert.ok(fastOn.attenuationDb>5,`low-latency attenuation ${fastOn.attenuationDb.toFixed(2)} dB`);
 assert.equal(normalOn.node.N,2048);assert.equal(fastOn.node.N,1024);
 assert.ok(normalOn.node.lastMeter.latency_ms<50);
 assert.ok(fastOn.node.lastMeter.latency_ms<25);
});

test('soft mask retains a speech-band tone in both analysis sizes',()=>{
 const normal=toneRetention(false),fast=toneRetention(true);
 assert.ok(normal.ratio>.85,`regular tone retention ${(normal.ratio*100).toFixed(1)}%`);
 assert.ok(fast.ratio>.80,`low-latency tone retention ${(fast.ratio*100).toFixed(1)}%`);
 for(const node of [normal.node,fast.node])assert.ok(Number.isFinite(node.nrAttenuationDb));
});

test('1–10 levels resample the IC-7300 1–15 calibration curve and keep only the soft mask active',()=>{
 assert.match(ui,/id="cf-spectral-level" min="1" max="10" step="1" value="3"/);
 assert.match(ui,/id="suppression-label"[^>]*>3 \/ 10<\/output>/);
 assert.match(ui,/id="chain-list" class="chain-list" hidden/);
 const a=ui.indexOf('const IC7300_NR_ALPHA_15='),b=ui.indexOf('const defs=',a);
 assert.ok(a>=0&&b>a,'IC-7300 calibration mapping exists');
 const context={};
 vm.runInNewContext(ui.slice(a,b)+'globalThis.levelStrength=spectralStrengthForLevel;',context);
 assert.ok(Math.abs(context.levelStrength(1)-.05)<1e-5);
 assert.ok(Math.abs(context.levelStrength(3)-.14444444444444443)<1e-5);
 assert.equal(context.levelStrength(10),1);
 const vals=Array.from({length:10},(_,i)=>context.levelStrength(i+1));
 assert.ok(vals.every((v,i)=>i===0||v>vals[i-1]));
 const start=ui.indexOf('function chainOrder(){'),end=ui.indexOf('const cfGatePresets=',start);
 const elements={'cf-spectral-level':{value:'3'}};
 const stage=vm.runInNewContext(ui.slice(start,end)+'({order:chainOrder(),enabled:chainEnabled(),strength:chainStrength()})',{ $:id=>elements[id],spectralStrengthForLevel:context.levelStrength });
 assert.deepEqual(JSON.parse(JSON.stringify(stage.order)),['spectral']);
 assert.deepEqual(JSON.parse(JSON.stringify(stage.enabled)),{spectral:true,mask:false,multi:false});
 assert.ok(Math.abs(stage.strength.spectral-.14444444444444443)<1e-9);
 assert.equal(stage.strength.mask,0);assert.equal(stage.strength.multi,0);
});
