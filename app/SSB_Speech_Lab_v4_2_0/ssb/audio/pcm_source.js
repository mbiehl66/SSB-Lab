// Bounded, configurable jitter buffer for the server's 1024-sample PCM blocks.
// Contest target is two blocks; Casual uses four. Drop oldest stale complete
// blocks rather than silently increasing latency indefinitely.
class PcmSource extends AudioWorkletProcessor {
 constructor(options={}){
  super();this.queue=[];this.current=null;this.offset=0;this.underruns=0;
  this.dropped=0;this.received=0;this.started=false;this.samples=0;
  this.target=options.processorOptions?.contest?2:4;
  this.port.onmessage=e=>{
   const m=e.data;if(!m)return;
   if(m.type==='stop'){this.stopped=true;this.queue.length=0;return;}
   if(m.type==='buffer-profile'){
    this.target=m.contest?2:4;this.trim();this.report();return;
   }
   if(m.type!=='pcm')return;
   this.queue.push(new Float32Array(m.buffer));this.received++;this.trim();
  };
 }
 trim(){while(this.queue.length>this.target+2){this.dropped+=this.queue.shift().length;}}
 report(){this.port.postMessage({type:'state',queued:this.queue.length,
  queuedSamples:this.queue.reduce((n,b)=>n+b.length,0)+(this.current?this.current.length-this.offset:0),
  underruns:this.underruns,droppedSamples:this.dropped,started:this.started,target:this.target});}
 process(inputs,outputs){
  if(this.stopped)return false;
  const out=outputs[0]?.[0];if(!out)return true;
  this.fill(out);
  // A muted receiver sends exact zeros, which slow down the filters after this.
  liftSilence(out,out,this.samples);
  return true;
 }
 fill(out){
  this.samples+=out.length;
  if(this.samples>=4800){this.samples%=4800;this.report();}
  if(!this.started){if(this.queue.length<this.target){out.fill(0);return;}this.started=true;}
  for(let i=0;i<out.length;i++){
   if(!this.current||this.offset>=this.current.length){
    this.current=this.queue.shift()||null;this.offset=0;
    if(!this.current){this.underruns++;this.started=false;out.fill(0,i);this.report();return;}
   }
   out[i]=this.current[this.offset++];
  }
 }
}
registerProcessor('pcm-source',PcmSource);
