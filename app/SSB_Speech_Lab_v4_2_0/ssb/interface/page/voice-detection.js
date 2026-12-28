function stopVad(){
 const old=live.vadSession;
 live.node?.port.postMessage({type:'vad_guidance',enabled:false,agreement:0});
 live.qsoActive=false;
 live.outputNode?.port.postMessage({type:'settings',vadEnabled:false,vadGainGuard:false,gateVadEnabled:false,qsoSession:null});
 if(!old&&!live.vadStarting)return;
 live.vadGeneration++;live.vadSession=null;live.vadStarting=false;
 if(old)fetch('/api/vad/close',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:old.id})}).catch(()=>{});
 if(selectedVadMode()==='off')vadStatus('off.');
}
async function startVad(){
 if(!live.outputNode||live.vadSession||live.vadStarting||live.vadError)return;
 const mode=selectedVadMode();if(mode==='off'||(fixedSsbOutput()&&!gateVadEligible()))return;
 const generation=++live.vadGeneration;
 live.vadStarting=true;vadStatus(mode==='qso'?'starting independent CF/DPDF analysis…':'starting detector…');
 try{
  const resp=await fetch('/api/vad/open',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode,attack_ms:Number($('vad-attack').value),hold_ms:Number($(mode==='v12_gate'?'gate-vad-hold':'vad-hold').value),release_ms:Number($('vad-release').value),threshold:Number($(mode==='v12_gate'?'gate-vad-threshold':'vad-threshold').value)})});
  const info=await resp.json();if(!resp.ok)throw Error(info.error||'Detector unavailable');
  if(generation!==live.vadGeneration||!live.outputNode||selectedVadMode()!==mode||listeningMode==='contest'||(mode==='v12_gate'&&!gateVadEligible())||(mode==='qso'&&appMode==='digital')){
    fetch('/api/vad/close',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:info.id})}).catch(()=>{});return;
  }
  live.vadSession={id:info.id,mode,seq:0,busy:false,queue:[],enqueued:0,failed:false};
  if(mode==='v12_gate'){live.outputNode.port.postMessage({type:'settings',vadEnabled:false,vadGainGuard:false,gateVadEnabled:true,qsoSession:null});vadStatus('Normalized v12 · CF gate protection active');return;}
  if(mode==='qso'){
   live.qsoActive=true;live.outputNode.port.postMessage({type:'settings',vadEnabled:false,vadGainGuard:false,qsoSession:info.id});
   vadStatus('QSO active · independent CF/DPDF · +1300 ms buffer · replaces RMS/LUFS when Normalize enabled.');return;
  }
  live.outputNode.port.postMessage({type:'settings',vadEnabled:true,vadGainGuard:mode==='cnn_gru',qsoSession:null});
  vadStatus($('vad-mode').value==='cnn_gru'?'CNN-GRU v7 active · conservative no-speech gain guard; no PSD guidance.':'WebRTC active ('+($('vad-mode').value==='dual'?'dual with mild Wiener probe + PSD guidance':'single receiver reference')+'; mode 2).');
 }catch(err){
  if(generation===live.vadGeneration){
   live.vadError=true;
   vadStatus('unavailable: '+err.message+(mode==='qso'?'. Install local v7 VAD and DPDFNet-2 8 kHz weights; baseline remains active.':'. Check optional detector dependencies; baseline remains active.'));
   live.outputNode?.port.postMessage({type:'settings',vadEnabled:false,vadGainGuard:false,gateVadEnabled:false});
  live.node?.port.postMessage({type:'vad_guidance',enabled:false,agreement:0});
  }
 }finally{if(generation===live.vadGeneration)live.vadStarting=false;}
}
function failQso(ss,error){
 if(live.vadSession!==ss||ss.failed)return;
 ss.failed=true;ss.queue.length=0;
 live.outputNode?.port.postMessage({type:'qso_failed',session:ss.id});
 fetch('/api/vad/close',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:ss.id})}).catch(()=>{});
 vadStatus('QSO analysis interrupted: '+error+' · delayed audio continues at unity; reapply VAD settings to restart.');
}
async function processQsoAudio(packet){
 const ss=live.vadSession;
 if(!ss||ss.mode!=='qso'||ss.id!==packet.session||ss.failed)return;
 if(packet.sequence!==ss.enqueued||ss.queue.length>=3){failQso(ss,'packet gap or inference backlog');return;}
 ss.enqueued++;ss.queue.push(packet);
 if(ss.busy)return;
 ss.busy=true;
 try{
  while(ss.queue.length&&live.vadSession===ss&&!ss.failed){
   const p=ss.queue.shift();
   const r=await fetch('/api/vad/frame?id='+encodeURIComponent(ss.id)+'&seq='+ss.seq,
     {method:'POST',headers:{'Content-Type':'application/octet-stream'},body:p.audio});
   const m=await r.json();if(!r.ok)throw Error(m.error||'analysis request failed');
   if(live.vadSession!==ss||ss.failed)return;
   if(m.seq!==ss.seq||!Array.isArray(m.frames))throw Error('invalid evidence packet');
   ss.seq++;
   live.outputNode?.port.postMessage({type:'qso_evidence',session:ss.id,frames:m.frames});
  }
 }catch(e){failQso(ss,e.message);}finally{ss.busy=false;}
}

async function processVadAudio(audio){
 const ss=live.vadSession;
 if(!ss||ss.mode==='qso')return;
 if(ss.busy){if(ss.mode==='v12_gate'){stopVad();live.vadError=true;vadStatus('analysis overrun — gate protection disabled; normal time gate remains active');}return;} // Do not skip frames in a causal v12 stream.
 ss.busy=true;
 try{
  const r=await fetch('/api/vad/frame?id='+encodeURIComponent(ss.id)+'&seq='+ss.seq,{
   method:'POST',headers:{'Content-Type':'application/octet-stream'},body:audio});
  const m=await r.json();if(!r.ok)throw Error(m.error||'VAD request failed');
  if(live.vadSession!==ss)return;
  ss.seq++;
  if(ss.mode==='v12_gate'){live.outputNode?.port.postMessage({type:'vad_gate_decision',protected:!!m.protected});vadStatus('v12 · p='+Number(m.probability).toFixed(2)+' · '+(m.protected?'speech protection '+Math.round(m.remaining_ms)+' ms':'normal time gate'));return;}
  live.outputNode?.port.postMessage({type:'vad_decision',fraction:
    $('vad-mode').value==='dual' ? (m.agreement_fraction??m.speech_fraction) : m.speech_fraction});
  // The conventional engine alone owns the noise PSD estimators. No control
  // traffic goes to the neural engine and internals.
  live.node?.port.postMessage({type:'vad_guidance',
    enabled:$('vad-mode').value==='dual',agreement:m.agreement_fraction??0});
  if($('vad-mode').value==='cnn_gru')vadStatus('CNN-GRU v7 · raw '+Math.round(100*m.raw_probability)+'% · persistence '+Math.round(100*m.speech_state)+'%');
  if($('vad-mode').value==='dual')vadStatus('dual active · raw '+Math.round(100*m.speech_fraction)+'% · Wiener '+Math.round(100*m.refined_fraction)+'% · agreement '+Math.round(100*m.agreement_fraction)+'%');
 }catch(e){
  if(live.vadSession===ss){stopVad();live.vadError=true;vadStatus('stream failed: '+e.message+'. Baseline detector remains active.');}
 }finally{ss.busy=false;}
}

