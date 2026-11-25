/* Minimal AudioWorklet runtime adapter, not a replacement DSP algorithm. */
'use strict';
const path=require('node:path');
const processors=new Map();
global.sampleRate=48000;
global.AudioWorkletProcessor=class {
 constructor(){this.messages=[];this.port={postMessage:m=>this.messages.push(m),onmessage:null};}
};
global.registerProcessor=(name,cls)=>processors.set(name,cls);
function create(bundle,name,options={}){
 require(path.resolve(__dirname,'../../worklets',bundle));
 return new (processors.get(name))({processorOptions:options});
}
function send(p,data){p.port.onmessage({data});}
function drain(p){return p.messages.splice(0);}
function encode(samples){const b=Buffer.alloc(samples.length*4);for(let i=0;i<samples.length;i++)b.writeFloatLE(samples[i],4*i);return b.toString('base64');}
function decode(pcm){const b=Buffer.from(pcm,'base64');if(!b.length||b.length%4)throw Error('Invalid PCM');const a=new Float32Array(b.length/4);for(let i=0;i<a.length;i++)a[i]=b.readFloatLE(i*4);return a;}
module.exports={create,send,drain,encode,decode};
