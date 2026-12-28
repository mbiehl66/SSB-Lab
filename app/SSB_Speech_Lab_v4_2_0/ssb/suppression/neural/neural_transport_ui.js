/* Main-thread control and diagnostics only; PCM never enters this module. */
'use strict';
const dpdfClock=()=>performance.timeOrigin+performance.now();
function recordDpdfMain(ss,event,extra={}){
 if(!ss)return;
 const rows=ss.mainTrace||(ss.mainTrace=[]);
 rows.push({t_ms:dpdfClock(),event,...extra});if(rows.length>1024)rows.shift();
}
let dpdfHeartbeat=performance.now();
setInterval(()=>{
 const t=performance.now(),gap=t-dpdfHeartbeat;dpdfHeartbeat=t;
 const ss=live.neuralStream;if(!ss||ss.stopped)return;
 ss.mainMaxGap=Math.max(ss.mainMaxGap||0,gap);
 if(gap>=50)recordDpdfMain(ss,'main-gap',{gap_ms:gap});
},20);
document.addEventListener('visibilitychange',()=>{const ss=live.neuralStream;if(ss&&!ss.stopped)recordDpdfMain(ss,'visibility',{state:document.visibilityState});});
for(const type of ['pointerdown','pointerup','change'])document.addEventListener(type,e=>{
 const ss=live.neuralStream;if(!ss||ss.stopped)return;
 const el=e.target.closest?.('#rig-band-track,#rig-band,#scope-wrap,#rig-rx-gain,#neural-buffer,#neural-block');
 if(el)recordDpdfMain(ss,'control',{action:type,control:el.id});
},{passive:true});
function dpdfMainSnapshot(ss,reason){return {time:new Date().toISOString(),reason,session_id:ss.id,packet_ms:ss.packetMs,main_max_gap_ms:Math.max(ss.mainMaxGap||0,performance.now()-dpdfHeartbeat),signal_s:$('rig-meter')?.textContent,noise_s:$('rig-noise-meter')?.textContent,input_snr:$('input-snr-text')?.textContent,visibility:document.visibilityState,pcm_queue_samples:live.pcmQueuedSamples??null,pcm_underruns:live.pcmUnderruns??null,pcm_dropped_samples:live.pcmDropped??null,worker:ss.workerTrace||ss.workerStatus||null,main_events:ss.mainTrace||[]};}
function saveDpdfFailureTrace(ss,reason){
 recordDpdfMain(ss,'failure',{reason});const data=dpdfMainSnapshot(ss,reason);window.ssbDpdfLastTimingTrace=data;
 try{localStorage.setItem('ssbDpdfTimingTraceV2',JSON.stringify(data));}catch(e){console.warn('DPDF trace storage failed',e);}
}
async function downloadDpdfDiagnostics(){
 let saved=window.ssbDpdfLastTimingTrace;try{if(!saved)saved=JSON.parse(localStorage.getItem('ssbDpdfTimingTraceV2')||'null');}catch(e){}
 const ss=live.neuralStream;
 if(ss&&!ss.stopped&&ss.worker){await new Promise(resolve=>{const timer=setTimeout(()=>{ss.snapshotDone=null;resolve();},500);ss.snapshotDone=()=>{clearTimeout(timer);ss.snapshotDone=null;resolve();};ss.worker.postMessage({type:'snapshot'});});}
 const active=ss?dpdfMainSnapshot(ss,'manual snapshot'):null;
 await Promise.all([saved,active].filter(x=>x?.session_id).map(async x=>{try{const r=await fetch('/api/neural/server-trace?id='+encodeURIComponent(x.session_id),{signal:AbortSignal.timeout(2000)});if(r.ok)x.server_trace=(await r.json()).events;}catch(e){x.server_trace_error=e.message;}}));
 if(!saved&&!active){liveSay('No DPDF timing trace yet.',true);return;}
 const url=URL.createObjectURL(new Blob([JSON.stringify({failed_session:saved||null,active_session:active},null,2)],{type:'application/json'}));
 const a=document.createElement('a');a.href=url;a.download='ssb-dpdf-timing-'+new Date().toISOString().replace(/[:.]/g,'-')+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
// DPDF-8 is the default but needs about twice the processing of DPDF-2. The
// saved choice is kept, so selecting DPDF-8 again or reloading tries it again.
function fallBackToDpdf2(ss,reason){
 if(ss.stopped||ss.stopping||live.neuralStream!==ss||!live.playing)return false;
 if(ss.dpdfModel!=='dpdfnet8'||dpdfModelMissing('dpdfnet2'))return false;
 saveDpdfFailureTrace(ss,'DPDF-8 '+reason);
 try{localStorage.setItem('ssbLastDpdfFailure',JSON.stringify({time:new Date().toISOString(),reason:'DPDF-8 '+reason,packet_ms:ss.packetMs,seq:ss.nextSeq||0}));}catch(e){}
 ss.stopping=true;$('dpdf-model').value='dpdfnet2';syncEngineButtons();
 neuralEngineChanged().then(()=>{
  if($('live-engine').value!=='dpdfnet'||selectedDpdfModel()!=='dpdfnet2'||live.neuralFailure)return;
  live.neuralFailure='DPDF-8 is too slow on this computer. Switched to DPDF-2.';neuralQuickStatus();
 });
 return true;
}
function connectDpdfWorker(ss,node){
 return new Promise((resolve,reject)=>{
  let ready=false,timer=null;
  const worker=new Worker('/neural_transport_worker.js?v='+encodeURIComponent(document.querySelector('script[src^="/neural_transport_ui.js"]')?.src.split('v=')[1]||Date.now()));ss.worker=worker;
  const ch=new MessageChannel();
  const failure=reason=>{if(!ready){clearTimeout(timer);reject(Error(reason));}else if(!ss.stopped)failNeural(ss,node,reason);};
  timer=setTimeout(()=>failure('Dedicated neural transport did not initialize'),3000);
  worker.onerror=e=>failure(e.message||'Dedicated neural transport error');
  worker.onmessageerror=()=>failure('Dedicated neural transport message error');
  worker.onmessage=e=>{
   if(ss.stopped)return;const m=e.data;
   if(m.type==='ready'){if(!ready){ready=true;clearTimeout(timer);recordDpdfMain(ss,'worker-ready');resolve();}return;}
   if(m.type==='snapshot'){ss.workerTrace=m.diagnostics;ss.snapshotDone?.();return;}
   if(m.type==='failure'){ss.workerTrace=m.diagnostics;ss.nextSeq=m.diagnostics.seq;
    if(m.tooSlow&&fallBackToDpdf2(ss,m.reason))return;
    failure(m.reason);
    // Selecting Conventional clears the status line; keep the reason visible.
    if(m.tooSlow&&ready){live.neuralFailure=(ss.dpdfModel==='dpdfnet8'?'DPDF-8':'DPDF-2')+' is too slow on this computer. Switched to Conventional.';neuralQuickStatus();}
    return;}
   if(m.type!=='status')return;
   ss.workerStatus=m;ss.nextSeq=m.seq;ss.queueDepth=m.queueDepth;ss.maxQueue=m.maxQueue;ss.maxRequest=m.maxRequest;ss.times=m.times;ss.roundtrips=m.roundtrips;
   if(ss!==live.neuralStream||ss.misses!==0)return;
   const mean=a=>a.length?a.reduce((x,y)=>x+y,0)/a.length:0,wall=mean(ss.roundtrips);
   $('neural-perf').textContent='Dedicated WebSocket · model avg '+mean(ss.times).toFixed(1)+' ms · transport avg '+wall.toFixed(1)+' ms / '+ss.packetMs+' ms · queued '+ss.queueDepth+' · max request '+ss.maxRequest.toFixed(1)+' ms · model waveform change '+(m.change??'—')+'% · output '+(m.rms??'—')+' dBFS'+(m.modelPeak===null||m.modelPeak===undefined?'':' · model peak '+m.modelPeak+' dBFS')+(wall<ss.packetMs?' · real-time throughput OK':' · TOO SLOW');
  };
  try{worker.postMessage({type:'init',session:{id:ss.id,packetMs:ss.packetMs,bufferMs:live.neuralDelayMs||Number($('neural-buffer').value)||240,maxLost:ss.dpdfModel==='dpdfnet8'?.12:.35,packetSamples:ss.packetSamples},port:ch.port1},[ch.port1]);node.port.postMessage({type:'transport-port',port:ch.port2},[ch.port2]);}catch(e){failure(e.message);}
 });
}
