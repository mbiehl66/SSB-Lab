// Independent model session for the *raw* AF meter, never for speaker gain.
let rawSnrVad=null,rawSnrRetryAt=0;
function rawSnrCloseId(id){if(id)fetch('/api/vad/close',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id})}).catch(()=>{});}
function stopRawSnrVad(retry=false){
 const s=rawSnrVad;rawSnrVad=null;
 if(retry)rawSnrRetryAt=performance.now()+3000;
 if(!s)return;
 s.abort.abort();
 if(s.node){s.node.port.onmessage=null;try{s.source.disconnect(s.node);}catch(e){}try{s.node.disconnect();s.node.port.close();}catch(e){}}
 rawSnrCloseId(s.id);
}
function rawSnrWanted(){return !remotePage()&&live.playing&&appMode==='ssb'&&listeningMode!=='contest'&&!!$('adaptive-rx')?.checked&&live.ctx?.sampleRate===48000;}
function ensureRawSnrVad(key){
 if(!rawSnrWanted()){stopRawSnrVad();return;}
 if(rawSnrVad&&rawSnrVad.key!==key){stopRawSnrVad();rawSnrRetryAt=0;}
 if(rawSnrVad||performance.now()<rawSnrRetryAt)return;
 const source=live.sourceMode==='usb'?live.ifNode:live.source,ctx=live.ctx;
 if(!source||!ctx||!live.silent)return;
 const s={key,source,ctx,abort:new AbortController(),id:null,node:null,seq:0,busy:false,lastEnd:null,lastReceived:null,meter:new StableSnrMeter(500),spectrum:new SSBRawSnr.RawSnrSpectrum(),result:null,low:Math.max(120,Number($('band_low').value)),high:processingHighHz()};
 rawSnrVad=s;
 (async()=>{
  try{
   await ctx.audioWorklet.addModule('/raw_snr_vad_worklet.js?v=1');
   if(rawSnrVad!==s)return;
   // Do not abort the open request: close its eventual ID if tuning changes.
   const r=await fetch('/api/vad/open',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:'cnn_gru',threshold:.5})});
   const j=await r.json();if(!r.ok||!j.id)throw Error(j.error||'Raw VAD unavailable');
   if(rawSnrVad!==s){rawSnrCloseId(j.id);return;}
   s.id=j.id;
   if(!rawSnrWanted()||live.ctx!==ctx){stopRawSnrVad();return;}
   s.node=new AudioWorkletNode(ctx,'ssb-raw-snr-vad',{numberOfInputs:1,numberOfOutputs:1,outputChannelCount:[1]});
   s.node.port.onmessage=e=>rawSnrPacket(s,e.data);
   s.node.onprocessorerror=()=>{if(rawSnrVad===s)stopRawSnrVad(true);};
   source.connect(s.node);s.node.connect(live.silent);
  }catch(e){if(rawSnrVad===s){stopRawSnrVad(true);console.warn('Raw SNR VAD unavailable; stable estimator retained',e);}}
 })();
}
async function rawSnrPacket(s,msg){
 if(rawSnrVad!==s)return;
 const end=msg?.end,age=(s.ctx.currentTime*48000-end)/48;
 // Reject gaps, stale messages, overlaps or backpressure rather than
 // concatenate non-contiguous VAD history. Never delay the audible stream.
 if(!rawSnrWanted()||!Number.isSafeInteger(end)||!(msg.audio instanceof ArrayBuffer)||msg.audio.byteLength!==19200||!Number.isFinite(age)||age< -5||age>200||s.busy||(s.lastEnd!==null&&end-s.lastEnd!==4800)){stopRawSnrVad(true);return;}
 s.lastEnd=end;s.busy=true;
 try{
  const spectrum=s.spectrum.push(new Float32Array(msg.audio));
  const r=await fetch('/api/vad/frame?id='+encodeURIComponent(s.id)+'&seq='+s.seq,{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:msg.audio,signal:s.abort.signal});
  const j=await r.json();if(rawSnrVad!==s)return;
  if(!r.ok||j.seq!==s.seq||!Number.isFinite(j.raw_probability)||j.raw_probability<0||j.raw_probability>1||(s.ctx.currentTime*48000-end)/48>200)throw Error('Invalid or late raw VAD decision');
  s.seq++;
  s.result=s.meter.observe(spectrum,48000/16384,s.low,s.high,end/48,j.raw_probability);
  s.lastReceived=end;
 }catch(e){if(rawSnrVad===s)stopRawSnrVad(true);}
 finally{s.busy=false;}
}
function rawSnrCandidate(base,key){
 const s=rawSnrVad;
 if(!s||s.key!==key||s.lastReceived===null||!rawSnrWanted())return base;
 const age=(s.ctx.currentTime*48000-s.lastReceived)/48;
 return SSBRawSnr.rawReferenceEligible(s.result,base,age)?{...s.result,state:'VAD-assisted estimate'}:base;
}
