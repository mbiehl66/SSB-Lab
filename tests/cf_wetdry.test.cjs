'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const root=path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0');
const source=fs.readFileSync(path.join(root,'worklets/live_worklet.js'),'utf8');
const ui=fs.readFileSync(path.join(root,'ssb/interface/interface.html'),'utf8');
let Processor;
vm.runInNewContext(source,{sampleRate:48000,AudioWorkletProcessor:class{constructor(){this.port={postMessage(){}};}},registerProcessor:(name,p)=>{Processor=p;}});
function make(wet,gate=false,bypass=false){
 const p=new Processor();
 p.onMessage({type:'parameters',params:{enable_blanker:false,enable_bandpass:false,enable_notch:false,enable_nr:true,enable_gate:gate,gate_threshold:0,gate_depth:20,gate_hold:0,gate_release:20,chain_enabled:{spectral:true,mask:false,multi:false},chain_strength:{spectral:.7,mask:0,multi:0}},bypass});
 p.onMessage({type:'mix',wet});
 return p;
}
function render(p,seconds=1){
 const y=[],r=[];
 for(let start=0;start<48000*seconds;start+=128){
  const x=Float32Array.from({length:128},(_,i)=>.03*Math.sin((i+start)*.17)+.01*Math.cos((i+start)*.31));
  const a=new Float32Array(128),b=new Float32Array(128);
  p.process([[x]],[[a,b]]);y.push(...a);r.push(...b);
 }
 return {y,r};
}
test('default, target validation and clamping',()=>{
 const p=new Processor();assert.equal(p.cfWet,.95);assert.equal(p.cfWetTarget,.95);
 p.onMessage({type:'mix',wet:NaN});assert.equal(p.cfWetTarget,.95);
 p.onMessage({type:'mix',wet:1.5});assert.equal(p.cfWetTarget,1);
 p.onMessage({type:'mix',wet:-1});assert.equal(p.cfWetTarget,0);
});
test('95% wet is a sample-aligned linear mix; reference unaffected',()=>{
 const full=render(make(1)),mix=render(make(.95)),dry=render(make(0));
 let max=0,ref=0,distinct=0;
 for(let i=12000;i<mix.y.length;i++){
  max=Math.max(max,Math.abs(mix.y[i]-(.95*full.y[i]+.05*full.r[i])));
  ref=Math.max(ref,Math.abs(dry.y[i]-full.r[i]),Math.abs(mix.r[i]-full.r[i]));
  distinct=Math.max(distinct,Math.abs(full.y[i]-full.r[i]));
 }
 assert.ok(max<1e-6, String(max));assert.ok(ref<1e-6,String(ref));assert.ok(distinct>1e-4);
});
test('bypass restores receiver reference without changing saved mix',()=>{
 const p=make(.95,false,true),o=render(p);
 assert.equal(p.cfWetTarget,.95);
 for(let i=12000;i<o.y.length;i++)assert.ok(Math.abs(o.y[i]-o.r[i])<1e-6);
 p.onMessage({type:'bypass',enabled:false});assert.equal(p.cfWetTarget,.95);
});
test('gate acts on blended audio; fast path remains reference',()=>{
 const p=make(.95,true),a=render(p),b=render(make(.95));
 let e=0,f=0;
 for(let i=24000;i<a.y.length;i++){e+=a.y[i]**2;f+=b.y[i]**2;}
 assert.ok(e<f*.03);
 const q=make(.95);q.onMessage({type:'parameters',params:{fast_path:true,low_latency:true},bypass:false});
 const z=render(q);for(let i=12000;i<z.y.length;i++)assert.ok(Math.abs(z.y[i]-z.r[i])<1e-6);
});
test('one UI slider drives both engines and mirrors remote state',()=>{
 assert.equal((ui.match(/id="neural-wet"/g)||[]).length,1);
 assert.match(ui,/id="neural-wet" type="range" min="80" max="100" value="95" step="5"/);
 assert.ok(ui.includes("classList.toggle('hidden',!on);"));
 const from=ui.indexOf('function neuralWetChanged(){'),to=ui.indexOf('// Switching changes only the processing branch',from);
 const messages=[],els={'neural-wet':{value:'90'},'neural-wet-readout':{},'dpdf-guard-status':{},'dpdf-input-guard':{checked:false},'neural-artifact':{value:'off'}};
 const ctx={$:id=>els[id],remotePage:()=>false,sendLiveSettings(){},suppressionOn:()=>true,live:{node:{port:{postMessage:m=>messages.push(m)}},neuralNode:{port:{postMessage:m=>messages.push(m)}}}};
 vm.runInNewContext(ui.slice(from,to)+'\nneuralWetChanged();',ctx);
 assert.equal(messages[0].wet,.9);assert.equal(messages[1].wet,.9);
 assert.equal(els['neural-wet-readout'].textContent,'90% wet / 10% dry');
 assert.ok(ui.includes("enhancement_wet:Number($('neural-wet').value)/100"));
});
