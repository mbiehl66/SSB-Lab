/* Ordered neural transport. Audio travels directly between the worklet and
 * this worker. The UI receives only status; no PCM crosses the UI thread. */
'use strict';
let port=null, session=null, queue=[], active=false, stopped=false, abort=null, seq=0;
let times=[],roundtrips=[],events=[],maxQueue=0,maxRequest=0,maxChunkGap=0,lastChunk=null,pending=null,lastReport=0;
const now=()=>performance.timeOrigin+performance.now();
function trace(event,extra={}){
 events.push({t_ms:now(),event,seq,queue:queue.length,...extra});if(events.length>2048)events.shift();
}
function snapshot(){return {seq,queueDepth:queue.length,maxQueue,maxRequest,maxChunkGap,pending,events:events.slice(),times:times.slice(),roundtrips:roundtrips.slice()};}
function status(extra={},force=false){const t=now();if(!force&&t-lastReport<500)return;lastReport=t;self.postMessage({type:'status',seq,queueDepth:queue.length,maxQueue,maxRequest,maxChunkGap,pending,times:times.slice(),roundtrips:roundtrips.slice(),...extra});}
function stop(){stopped=true;abort?.abort();queue=[];port?.close();}
function fail(reason){if(stopped)return;trace('failure',{reason});self.postMessage({type:'failure',reason,diagnostics:snapshot()});stop();}
async function pump(){
 if(active||stopped)return;active=true;
 try{
  while(queue.length&&!stopped){
   const chunks=queue.splice(0,Math.min(4,queue.length)),start=now(),size=session.packetSamples*4;
   const payload=new Uint8Array(chunks.length*size);
   for(let i=0;i<chunks.length;i++){
    if(chunks[i].audio.byteLength!==size)throw Error('Neural input packet length mismatch');
    payload.set(new Uint8Array(chunks[i].audio),i*size);
   }
   pending={seq,count:chunks.length,t_ms:start};trace('request-start',{count:chunks.length});
   let response,result;
   for(let attempt=0;attempt<2;attempt++){
    try{
     const url=new URL('/api/neural/frame',self.location.href);url.searchParams.set('id',session.id);url.searchParams.set('seq',seq);url.searchParams.set('count',chunks.length);
     response=await fetch(url,{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:payload,signal:abort.signal});
     if(!response.ok){const j=await response.json().catch(()=>({}));const e=Error(j.error||'Neural inference HTTP '+response.status);e.modelFailure=true;throw e;}
     result=await response.arrayBuffer();if(result.byteLength!==payload.byteLength)throw Error('Neural response length mismatch');break;
    }catch(e){if(stopped||abort.signal.aborted||e.modelFailure)throw e;trace('retry',{attempt,error:e.message});if(attempt===1)throw Error('transport failed after retry: '+e.message);}
   }
   if(stopped)break;
   const ms=now()-start,elapsed=Number(response.headers.get('X-Inference-Ms'));
   maxRequest=Math.max(maxRequest,ms);trace('request-end',{count:chunks.length,request_ms:ms,inference_ms:elapsed});pending=null;
   times.push(elapsed);roundtrips.push(ms/chunks.length);if(times.length>50)times.shift();if(roundtrips.length>50)roundtrips.shift();
   seq+=chunks.length;
   for(let i=0;i<chunks.length;i++){const audio=result.slice(i*size,(i+1)*size);port.postMessage({type:'result',start:chunks[i].start,audio},[audio]);}
   status({change:response.headers.get('X-Neural-Change-Pct'),rms:response.headers.get('X-Neural-Output-Rms-Db'),modelPeak:response.headers.get('X-Neural-Model-Peak-Db')});
  }
 }catch(e){if(!stopped)fail('request '+seq+': '+e.message);}finally{active=false;}
}
self.onmessage=e=>{
 const m=e.data;
 if(m.type==='stop'){stop();return;}
 if(m.type==='snapshot'){self.postMessage({type:'snapshot',diagnostics:snapshot()});return;}
 if(m.type!=='init'||session)return;
 session=m.session;port=m.port;abort=new AbortController();
 port.onmessage=e=>{
  const m=e.data;if(stopped)return;
  if(m.type==='transport-ready'){self.postMessage({type:'ready'});return;}
  if(m.type!=='chunk')return;
  const t=now();if(lastChunk!==null)maxChunkGap=Math.max(maxChunkGap,t-lastChunk);lastChunk=t;
  queue.push(m);maxQueue=Math.max(maxQueue,queue.length);trace('chunk',{start:m.start});
  if(queue.length>Math.ceil(500/session.packetMs)){
   const avg=roundtrips.length?roundtrips.reduce((a,b)=>a+b,0)/roundtrips.length:null;
   fail('packet backlog '+queue.length*session.packetMs+' ms; HTTP average '+(avg===null?'unavailable':avg.toFixed(1)+' ms')+' / '+session.packetMs+' ms audio per packet');return;
  }
  pump();
 };
 port.onmessageerror=()=>fail('audio transport message error');
};
