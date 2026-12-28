/* Ordered neural transport. Audio travels directly between the worklet and
 * this worker. The UI receives only status; no PCM crosses the UI thread. */
'use strict';
let port=null, session=null, queue=[], active=false, stopped=false, socket=null, seq=0, readyPort=false, readySocket=false, cancelRequest=null, retries=0;
// A short stall must not end DPDF. The same request is retried (the server
// returns a cached reply if it already ran), and audio that can no longer be
// played in time is skipped; the worklet plays it unprocessed meanwhile.
const GIVE_UP_MS=8000,WINDOW_MS=10000,MIN_EVIDENCE_MS=5000,MAX_LOST=.35;
let skipped=0,recoveries=0,recent=[];
let times=[],roundtrips=[],events=[],maxQueue=0,maxRequest=0,maxChunkGap=0,lastChunk=null,pending=null,lastReport=0;
const now=()=>performance.timeOrigin+performance.now();
function trace(event,extra={}){
 events.push({t_ms:now(),event,seq,queue:queue.length,...extra});if(events.length>2048)events.shift();
}
function snapshot(){return {seq,queueDepth:queue.length,maxQueue,maxRequest,maxChunkGap,pending,retries,skipped,recoveries,events:events.slice(),times:times.slice(),roundtrips:roundtrips.slice()};}
function status(extra={},force=false){const t=now();if(!force&&t-lastReport<500)return;lastReport=t;self.postMessage({type:'status',seq,queueDepth:queue.length,maxQueue,maxRequest,maxChunkGap,pending,retries,skipped,recoveries,times:times.slice(),roundtrips:roundtrips.slice(),...extra});}
function disconnect(){const ws=socket;socket=null;if(ws)try{ws.close();}catch(e){}}
function stop(){stopped=true;cancelRequest?.(Error('transport stopped'));disconnect();queue=[];port?.close();}
function maybeReady(){if(!stopped&&readyPort&&readySocket)self.postMessage({type:'ready'});}
function openSocket(timeout){
 return new Promise((resolve,reject)=>{
  if(stopped){reject(Error('transport stopped'));return;}
  const url=new URL('/api/neural/ws',self.location.href);url.protocol=url.protocol==='https:'?'wss:':'ws:';url.searchParams.set('id',session.id);
  let ws;try{ws=new WebSocket(url.href);}catch(e){reject(e);return;}
  socket=ws;ws.binaryType='arraybuffer';let settled=false;
  const finish=(error)=>{if(settled)return;settled=true;clearTimeout(timer);ws.onopen=ws.onerror=ws.onclose=null;if(error){if(socket===ws)disconnect();reject(error);}else{trace('ws-open');resolve(ws);}};
  const timer=setTimeout(()=>finish(Error('WebSocket connection timeout')),timeout);
  ws.onopen=()=>finish();ws.onerror=()=>finish(Error('WebSocket connection error'));ws.onclose=()=>finish(Error('WebSocket closed before opening'));
 });
}
function request(ws,payload,count,timeout){
 return new Promise((resolve,reject)=>{
  let settled=false;
  const finish=(error,value)=>{if(settled)return;settled=true;clearTimeout(timer);cancelRequest=null;ws.onmessage=ws.onerror=ws.onclose=null;error?reject(error):resolve(value);};
  const timer=setTimeout(()=>finish(Error('WebSocket response timeout')),timeout);
  cancelRequest=finish;
  ws.onerror=()=>finish(Error('WebSocket error'));ws.onclose=()=>finish(Error('WebSocket closed'));
  ws.onmessage=e=>{
   try{
    if(typeof e.data==='string'){const m=JSON.parse(e.data),err=Error(m.error||'Neural server error');err.modelFailure=true;throw err;}
    const data=e.data;if(!(data instanceof ArrayBuffer)||data.byteLength<4)throw Error('Invalid neural response');
    const n=new DataView(data).getUint32(0,true);if(n>4096||4+n+payload.byteLength!==data.byteLength)throw Error('Neural response length mismatch');
    const meta=JSON.parse(new TextDecoder().decode(new Uint8Array(data,4,n)));
    if(meta.seq!==seq||meta.count!==count||!Number.isFinite(meta.inference_ms))throw Error('Unexpected neural response sequence');
    finish(null,{result:data.slice(4+n),meta});
   }catch(error){finish(error);}
  };
  const msg=new Uint8Array(8+payload.byteLength),v=new DataView(msg.buffer);v.setUint32(0,seq,true);v.setUint32(4,count,true);msg.set(payload,8);
  try{ws.send(msg);}catch(e){finish(e);}
 });
}
function fail(reason,tooSlow=false){if(stopped)return;trace('failure',{reason});self.postMessage({type:'failure',reason,tooSlow,diagnostics:snapshot()});stop();}
function note(count,lost,reply=false){
 const t=now();recent.push({t,count,lost,reply});while(recent.length&&t-recent[0].t>WINDOW_MS)recent.shift();
}
// Report a computer that is too slow all the time, not one that was busy once.
function checkSpeed(){
 const total=recent.reduce((a,x)=>a+x.count,0),bad=recent.filter(x=>x.lost),lateReplies=bad.filter(x=>x.reply).length,lost=bad.reduce((a,x)=>a+x.count,0);
 if(total*session.packetMs<MIN_EVIDENCE_MS||lateReplies<3||lost/total<=(session.maxLost??MAX_LOST))return;
 const avg=roundtrips.length?roundtrips.reduce((a,b)=>a+b,0)/roundtrips.length:null;
 const error=Error('too slow on this computer: '+Math.round(100*lost/total)+'% of recent audio missed its deadline; transport average '+(avg===null?'unavailable':avg.toFixed(1)+' ms')+' / '+session.packetMs+' ms audio per packet');
 error.tooSlow=true;throw error;
}
// Keep only audio that can still be played in time.
function skipLate(){
 const keep=Math.max(1,Math.min(4,Math.floor((session.bufferMs||240)/session.packetMs/2)));
 if(queue.length*session.packetMs<=Math.max(session.bufferMs||240,2*session.packetMs))return;
 const n=queue.length-keep;if(n<=0)return;
 queue.splice(0,n);skipped+=n;note(n,true);trace('skip-late',{count:n});
}
async function pump(){
 if(active||stopped)return;active=true;
 try{
  while(queue.length&&!stopped){
   skipLate();
   const chunks=queue.splice(0,Math.min(4,queue.length)),start=now(),size=session.packetSamples*4;
   const payload=new Uint8Array(chunks.length*size);
   for(let i=0;i<chunks.length;i++){
    if(chunks[i].audio.byteLength!==size)throw Error('Neural input packet length mismatch');
    payload.set(new Uint8Array(chunks[i].audio),i*size);
   }
   pending={seq,count:chunks.length,t_ms:start};trace('request-start',{count:chunks.length});
   let response,result;
   for(let attempt=0;;attempt++){
    const from=now();
    try{
     if(!socket||socket.readyState!==WebSocket.OPEN)await openSocket(Math.min(1000,180*(attempt+1)));
     // Slow computers need longer for several packets than for one.
     const r=await request(socket,payload,chunks.length,Math.min(2000,(160+80*(chunks.length-1))*2**attempt));response=r.meta;result=r.result;
     if(attempt)recoveries++;break;
    }catch(e){
     if(stopped||e.modelFailure)throw e;disconnect();trace('retry',{attempt,error:e.message});retries++;
     if(now()-start>GIVE_UP_MS)throw Error('no answer from the DPDF model for '+Math.round((now()-start)/1000)+' s: '+e.message);
     // A refused connection fails at once; do not spin.
     const rest=100-(now()-from);if(rest>0)await new Promise(r=>setTimeout(r,rest));
    }
   }
   if(stopped)break;
   const ms=now()-start,elapsed=response.inference_ms;
   maxRequest=Math.max(maxRequest,ms);trace('request-end',{count:chunks.length,request_ms:ms,inference_ms:elapsed,cached:response.cached,server_lock_ms:response.lock_ms,server_received_ms:response.received_ms,server_ready_ms:response.ready_ms});pending=null;
   times.push(elapsed);roundtrips.push(ms/chunks.length);if(times.length>50)times.shift();if(roundtrips.length>50)roundtrips.shift();
   seq+=chunks.length;
   const late=chunks.filter(c=>now()-c.at>(session.bufferMs||240)).length;
   if(late)note(late,true,true);if(late<chunks.length)note(chunks.length-late,false);
   for(let i=0;i<chunks.length;i++){const audio=result.slice(i*size,(i+1)*size);port.postMessage({type:'result',start:chunks[i].start,audio},[audio]);}
   checkSpeed();
   status({change:response.change,rms:response.rms,modelPeak:response.model_peak});
  }
 }catch(e){if(!stopped)fail(e.tooSlow?e.message:'request '+seq+': '+e.message,!!e.tooSlow);}finally{active=false;}
}
self.onmessage=e=>{
 const m=e.data;
 if(m.type==='stop'){stop();return;}
 if(m.type==='snapshot'){self.postMessage({type:'snapshot',diagnostics:snapshot()});return;}
 if(m.type!=='init'||session)return;
 session=m.session;port=m.port;
 openSocket(1200).then(()=>{readySocket=true;maybeReady();}).catch(e=>fail(e.message));
 port.onmessage=e=>{
  const m=e.data;if(stopped)return;
  if(m.type==='transport-ready'){readyPort=true;maybeReady();return;}
  if(m.type!=='chunk')return;
  const t=now();if(lastChunk!==null)maxChunkGap=Math.max(maxChunkGap,t-lastChunk);lastChunk=t;
  m.at=t;queue.push(m);maxQueue=Math.max(maxQueue,queue.length);trace('chunk',{start:m.start});
  // While one request is pending, bound the memory used by waiting audio.
  while(queue.length*session.packetMs>1000){queue.shift();skipped++;note(1,true);}
  pump();
 };
 port.onmessageerror=()=>fail('audio transport message error');
};
