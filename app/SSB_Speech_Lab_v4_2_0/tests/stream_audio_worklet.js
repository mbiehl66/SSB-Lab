#!/usr/bin/env node
// SPDX-License-Identifier: GPL-3.0-or-later
// Headless execution of EXACT app-generated AudioWorklet code in 128-frame
// WebAudio render quanta; independent processor instance for each test case.
// The Python driver streams real model packets through the same worklet's
// message protocol and injects them according to a causal delivery schedule.
'use strict';
const fs=require('fs'),path=require('path'),vm=require('vm');
const args=Object.fromEntries(process.argv.slice(2).map(x=>{const i=x.indexOf('=');if(i<0)throw Error('Expected key=value: '+x);return[x.slice(0,i),x.slice(i+1)]}));
for(const k of ['mode','source','dest','config'])if(!args[k])throw Error('Missing '+k);
const root=path.resolve(__dirname,'..');
const config=JSON.parse(fs.readFileSync(args.config,'utf8'));
const src=fs.readFileSync(args.source);
if(src.length%4)throw Error('Input not float32');
const audio=new Float32Array(src.buffer.slice(src.byteOffset,src.byteOffset+src.byteLength));
const out=new Float32Array(audio.length);
const quanta=128, sr=48000;
const messages=[],classes={};
class AudioWorkletProcessor {
  constructor(){
    this.port={onmessage:null,postMessage:(m)=>{messages.push(m);}};
  }
}
const context=vm.createContext({
  sampleRate:sr,AudioWorkletProcessor,registerProcessor:(name,ctor)=>{classes[name]=ctor;},
  Math,Set,Map,Float32Array,Float64Array,Int32Array,Uint32Array,Array,Object,
  Number,JSON,console
});
const sourceFile=args.mode.startsWith('neural')?'neural_worklet.js':'live_worklet.js';
vm.runInContext(fs.readFileSync(path.join(root,'worklets',sourceFile),'utf8'),context,{filename:sourceFile});
const processor=args.mode.startsWith('neural')
 ? new classes['ssb-neural-monitor']({processorOptions:{engine:config.engine,packetMs:20,bufferMs:120}})
 : new classes['ssb-live-dsp']();
if(!processor)throw Error('AudioWorklet processor not registered');
const params={
 enable_blanker:false,enable_notch:false,enable_bandpass:!!config.bandpass,
 band_low:config.low||850,band_high:config.high||1150,band_order:4,
 blank_threshold:11,blank_max_ms:2,blanker_mode:'classic',notch:0,
 enable_nr:false,enable_gate:false,gate_depth:0,adaptive_wide_noise:false,
 level_match:false
};
const send=m=>{
 if(typeof processor.onMessage==='function')processor.onMessage(m);
 else processor.port.onmessage({data:m});
};
if(args.mode==='conv'){
 const L=Number(config.level||0);
 const strength=L===2?{mask:.20,spectral:.34,multi:.04}:
   L===3?{mask:.22,spectral:.39,multi:.06}:null;
 Object.assign(params,{enable_nr:L!==0,fast_path:L===0,
   chain_order:['mask','spectral','multi'],
   chain_enabled:{mask:L!==0,spectral:L!==0,multi:L!==0},
   chain_strength:strength||{mask:0,spectral:0,multi:0}});
 send({type:'parameters',params,bypass:L===0});
}else{
 send({type:'frontParameters',params});
 send({type:'settings',wet:Number(config.wet||0),
   bypass:false,adaptiveWet:false,artifactMode:'off',dpdfInputGuard:false});
 send({type:'activate'});
}
let packets=null,delivered=0,seen=0;
if(args.mode==='neural-replay'){
 if(!args.packets)throw Error('Missing processed packets');
 const buff=fs.readFileSync(args.packets);
 if(buff.length!==audio.length*4)throw Error('Neural packet data size mismatch '+buff.length+' vs '+audio.length*4);
 packets=new Float32Array(buff.buffer.slice(buff.byteOffset,buff.byteOffset+buff.byteLength));
}
let collected=[],num=0,monitors=[];
for(let start=0;start<audio.length;start+=quanta){
 if(packets){
   const delaySamples=Math.round(Number(config.delivery_ms||40)*sr/1000);
   while((delivered+1)*960+delaySamples<=start&&
         (delivered+1)*960<=packets.length){
     const a=packets.slice(delivered*960,(delivered+1)*960);
     send({type:'result',start:delivered*960,audio:a.buffer});
     delivered++;
   }
 }
 const input=audio.slice(start,Math.min(start+quanta,audio.length));
 const frame=new Float32Array(quanta);frame.set(input);
 const result=[new Float32Array(quanta),new Float32Array(quanta)];
 processor.process([[frame]],[[...result]]);
 out.set(result[0].subarray(0,input.length),start);
 for(const m of messages.splice(0)){
   if(m.type==='chunk'){
     collected.push(new Float32Array(m.audio).slice());num++;
   }else if(m.type==='monitor'||m.type==='meter')monitors.push(m);
 }
}
fs.writeFileSync(args.dest,Buffer.from(out.buffer));
if(args.mode==='neural-front'){
 const combined=new Float32Array(collected.length*960);
 for(let i=0;i<collected.length;i++)combined.set(collected[i],i*960);
 if(!args.packets)throw Error('missing output packet path');
 fs.writeFileSync(args.packets,Buffer.from(combined.buffer));
}
if(args.metrics){
 const mon=monitors[monitors.length-1]||{};
 fs.writeFileSync(args.metrics,JSON.stringify({mode:args.mode,quanta:Math.ceil(audio.length/quanta),
   produced_packets:num,delivered_packets:delivered,monitor:mon}));
}
