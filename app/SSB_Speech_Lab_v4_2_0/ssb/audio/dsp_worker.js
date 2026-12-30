/* Runs the live AudioWorklet processors in an ordinary worker, driven by the
   radio's PCM instead of the browser's audio callback. The processors are the
   same generated files; see worker_audio.js for when this route is used. */
'use strict';
const sampleRate=48000,BLOCK=1024,QUANTUM=128;
const processors=new Map(),nodes=new Map(),links=[],taps=[];
let creating=null;
class AudioWorkletProcessor{
 constructor(){const id=creating;this.port={onmessage:null,start(){},postMessage:(data,transfer)=>postMessage({id,data},transfer||[])};}
}
function registerProcessor(name,type){processors.set(name,type);}
self.AudioWorkletProcessor=AudioWorkletProcessor;self.registerProcessor=registerProcessor;self.sampleRate=sampleRate;
// Signal order. Every connection in the page runs from a lower to a higher rank.
const RANK={'pcm-source':0,'ssb-if-auto':1,'ssb-front-end':2,'ssb-live-dsp':3,'ssb-neural-monitor':3,'ssb-output-rms':4};
// Replaces the worklet's jitter buffer: a block is processed when it arrives,
// and the player in the page does the buffering.
class PcmInput extends AudioWorkletProcessor{
 constructor(){super();this.block=null;this.offset=0;this.samples=0;
  this.port.onmessage=e=>{if(e.data?.type==='pcm'){this.block=new Float32Array(e.data.buffer);this.offset=0;render();}else if(e.data?.type==='stop')this.stopped=true;};}
 process(inputs,outputs){
  if(this.stopped)return false;
  const out=outputs[0][0];if(this.block)out.set(this.block.subarray(this.offset,this.offset+QUANTUM));
  this.offset+=QUANTUM;
  // As in the worklet, exact zeros would slow down the filters that follow.
  for(let i=0;i<out.length;i++)if(out[i]<1e-9&&out[i]>-1e-9)out[i]=(Math.random()*2-1)*1e-9;
  return true;
 }
}
let order=[];
const sortNodes=()=>{order=[...nodes.values()].sort((a,b)=>a.rank-b.rank);};
function removeNode(id){
 nodes.delete(id);sortNodes();
 for(const list of [links,taps])for(let i=list.length;i--;)if(list[i].from===id||list[i].to===id)list.splice(i,1);
}
function inputOf(node){
 const sources=links.filter(l=>l.to===node.id).map(l=>nodes.get(l.from)?.outputs[l.output]).filter(Boolean);
 if(sources.length<2)return sources[0]||[];
 // Two branches overlap briefly while the enhancement engine is switched.
 const channels=Math.max(...sources.map(s=>s.length));
 return Array.from({length:channels},(_,c)=>{const sum=new Float32Array(QUANTUM);for(const s of sources){const x=s[Math.min(c,s.length-1)];for(let i=0;i<QUANTUM;i++)sum[i]+=x[i];}return sum;});
}
function render(){
 const slots=taps.reduce((n,t)=>Math.max(n,t.slot+t.channels),0),out=new Float32Array(slots*BLOCK),started=performance.now();
 for(let at=0;at<BLOCK;at+=QUANTUM){
  for(const node of order){
   for(const output of node.outputs)for(const channel of output)channel.fill(0);
   try{if(node.processor.process([inputOf(node)],node.outputs,{})===false)removeNode(node.id);}
   catch(e){removeNode(node.id);postMessage({id:node.id,error:String(e?.message||e)});}
  }
  for(const t of taps){const output=nodes.get(t.from)?.outputs[t.output];if(output)for(let c=0;c<t.channels;c++)out.set(output[c],(t.slot+c)*BLOCK+at);}
 }
 postMessage({audio:out,slots,ms:performance.now()-started},[out.buffer]);
}
onmessage=e=>{
 const m=e.data;
 if(m.op==='load'){
  try{importScripts(m.url);postMessage({loaded:m.url});}catch(error){postMessage({loaded:m.url,error:String(error?.message||error)});}
 }else if(m.op==='create'){
  creating=m.id;
  try{
   const Type=m.name==='pcm-source'?PcmInput:processors.get(m.name);if(!Type)throw Error('Unknown processor '+m.name);
   nodes.set(m.id,{id:m.id,rank:RANK[m.name],outputs:m.channels.map(n=>Array.from({length:n},()=>new Float32Array(QUANTUM))),processor:new Type({processorOptions:m.processorOptions||{}})});sortNodes();
  }catch(error){postMessage({id:m.id,error:String(error?.message||error)});}
 }else if(m.op==='message')nodes.get(m.id)?.processor.port.onmessage?.({data:m.data});
 else if(m.op==='link')links.push({from:m.from,output:m.output,to:m.to});
 else if(m.op==='unlink'){for(let i=links.length;i--;)if(links[i].from===m.from&&(m.to==null||links[i].to===m.to))links.splice(i,1);}
 else if(m.op==='tap')taps.push({from:m.from,output:m.output,slot:m.slot,channels:m.channels});
 else if(m.op==='untap'){for(let i=taps.length;i--;)if(taps[i].slot===m.slot)taps.splice(i,1);}
};
