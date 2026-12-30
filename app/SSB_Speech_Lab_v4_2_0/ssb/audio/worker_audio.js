/* An alternative to AudioWorklet for computers on which the browser's audio
   callback cannot keep up. The same processors run in a worker (dsp_worker.js).
   Their finished sound is scheduled as ordinary audio buffers, so the audio
   callback only plays them. This adds a buffer, so it is not the normal route:
   the sound check in the page selects it after measuring a slow audio clock,
   and the choice is kept for this browser version. */
'use strict';
const AUDIO_ROUTE_KEY='ssbAudioRouteV1';
function workerAudioWanted(){try{return localStorage.getItem(AUDIO_ROUTE_KEY)===navigator.userAgent;}catch(e){return false;}}
function chooseWorkerAudio(){try{localStorage.setItem(AUDIO_ROUTE_KEY,navigator.userAgent);}catch(e){}}
class WorkerAudio{
 constructor(ctx,url,{contest=false}={}){
  this.ctx=ctx;this.nodes=new Map();this.loading=new Map();this.tapped=new Map();this.nextId=1;this.next=0;
  // Grows after a gap, up to 0.4 s, until playback is continuous.
  this.lead=contest?.05:.12;this.gaps=0;this.droppedSamples=0;this.source=null;this.loadShare=0;
  this.splitter=ctx.createChannelSplitter(16);
  this.worker=new Worker(url);
  this.worker.onerror=e=>{for(const l of this.loading.values())l.reject(Error(e.message||'audio worker failed'));this.loading.clear();for(const n of this.nodes.values())n.onprocessorerror?.(e);};
  this.worker.onmessage=e=>this.receive(e.data);
 }
 receive(m){
  if(m.audio){this.play(m);return;}
  if(m.loaded){const l=this.loading.get(m.loaded);this.loading.delete(m.loaded);if(m.error)l?.reject(Error(m.error));else l?.resolve();return;}
  const node=this.nodes.get(m.id);if(!node)return;
  if(m.error){console.warn('Audio worker:',m.error);node.onprocessorerror?.(Error(m.error));return;}
  node.port.onmessage?.({data:m.data});
 }
 // Contest or Casual selected during playback: a shorter buffer drops what is queued beyond it.
 setProfile(contest){this.lead=contest?.05:.12;this.shorten=contest;}
 load(url){return new Promise((resolve,reject)=>{this.loading.set(url,{resolve,reject});this.worker.postMessage({op:'load',url});});}
 node(name,options={}){const n=new WorkerAudioNode(this,this.nextId++,name,options);this.nodes.set(n.id,n);if(name==='pcm-source')this.source=n;return n;}
 play({audio,slots,ms}){
  const ctx=this.ctx,frames=1024,length=frames/ctx.sampleRate;
  this.loadShare+=.05*(ms/1000/length-this.loadShare);
  if(!slots||ctx.state!=='running'){this.next=0;return;}
  const now=ctx.currentTime;
  if(this.next<now+.003){
   if(this.next){this.gaps++;this.lead=Math.min(.4,this.lead+.04);}
   this.next=now+this.lead;
   this.shorten=false;
  }else if(this.next-now>this.lead+(this.shorten?.02:.1)){this.droppedSamples+=frames;return;} // the radio's clock runs ahead
  this.shorten=false;
  const buffer=ctx.createBuffer(slots,frames,ctx.sampleRate),player=ctx.createBufferSource();
  for(let c=0;c<slots;c++)buffer.copyToChannel(audio.subarray(c*frames,(c+1)*frames),c);
  player.buffer=buffer;player.channelInterpretation='discrete';player.connect(this.splitter);player.start(this.next);this.next+=length;
  if((this.tick=(this.tick||0)+1)%5===0)this.source?.port.onmessage?.({data:{type:'state',queuedSamples:Math.round((this.next-now)*ctx.sampleRate),underruns:this.gaps,droppedSamples:this.droppedSamples}});
 }
 // One output of a processor, as a native node.
 tap(node,output){
  const key=node.id+':'+output;let t=this.tapped.get(key);if(t)return t;
  const channels=node.channels[output],used=new Set([...this.tapped.values()].flatMap(x=>Array.from({length:x.channels},(_,c)=>x.slot+c)));
  let slot=0;while(Array.from({length:channels},(_,c)=>slot+c).some(s=>used.has(s)))slot++;
  if(slot+channels>16)throw Error('Too many audio outputs');
  const native=channels===1?this.ctx.createGain():this.ctx.createChannelMerger(channels);
  for(let c=0;c<channels;c++)this.splitter.connect(native,slot+c,channels===1?0:c);
  t={slot,channels,native};this.tapped.set(key,t);
  this.worker.postMessage({op:'tap',from:node.id,output,slot,channels});return t;
 }
 forget(node){
  for(const [key,t] of this.tapped)if(key.startsWith(node.id+':')){
   this.tapped.delete(key);this.worker.postMessage({op:'untap',slot:t.slot});
   for(let c=0;c<t.channels;c++)try{this.splitter.disconnect(t.native,t.slot+c);}catch(e){}
   try{t.native.disconnect();}catch(e){}
  }
  this.nodes.delete(node.id);
 }
 close(){this.worker.terminate();this.nodes.clear();try{this.splitter.disconnect();}catch(e){}}
}
// The parts of AudioWorkletNode that the page uses.
class WorkerAudioNode{
 constructor(host,id,name,options){
  this.host=host;this.id=id;this.channels=options.outputChannelCount||[1];this.onprocessorerror=null;
  host.worker.postMessage({op:'create',id,name,channels:this.channels,processorOptions:options.processorOptions});
  this.port={onmessage:null,close(){},postMessage:(data,transfer)=>{
   host.worker.postMessage({op:'message',id,data},transfer||[]);
   if(data?.type==='stop')host.forget(this);
   if(data?.type==='buffer-profile')host.setProfile(!!data.contest);
  }};
 }
 connect(target,output=0,input=0){
  if(target instanceof WorkerAudioNode)this.host.worker.postMessage({op:'link',from:this.id,output,to:target.id});
  else this.host.tap(this,output).native.connect(target,0,input);
  return target;
 }
 disconnect(target,output){
  if(target===undefined){
   this.host.worker.postMessage({op:'unlink',from:this.id});
   for(const [key,t] of this.host.tapped)if(key.startsWith(this.id+':'))try{t.native.disconnect();}catch(e){}
  }else if(target instanceof WorkerAudioNode)this.host.worker.postMessage({op:'unlink',from:this.id,to:target.id});
  else for(const [key,t] of this.host.tapped)if(key.startsWith(this.id+':')&&(output===undefined||key===this.id+':'+output))try{t.native.disconnect(target);}catch(e){}
 }
}
