function liveSay(m,error=false){const el=$('live-status');if(!el)return;el.textContent=m;el.classList.toggle('error',error);}
function fmtTime(t){const n=Math.max(0,Math.floor(t));return String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0');}
// Contest path is a processing-route selection, NOT a clickless noise-reduction preset.
// The fastest mode uses the already shared receiver front end; it does not enable
// adaptive v3, because it adds 12 ms of lookahead.
let listeningMode='casual',savedCasualEngine='conventional',savedCasualBuffer='120',savedCasualPacket='20',listeningModeBusy=false;
function updateListeningModeButtons(){
 for(const mode of ['contest','casual']){
  const b=$('mode-'+mode);if(!b)continue;
  const active=mode===listeningMode;b.classList.toggle('active',active);b.setAttribute('aria-pressed',String(active));
 }
 const d=$('mode-description');if(d)d.textContent=listeningMode==='contest'
  ?'Lowest latency: zero-latency blanker; DPDF 60 ms buffer.'
  :'Full enhancement: conventional or DPDFNet-8.';
}
async function selectListeningMode(mode){
 if(!['contest','casual'].includes(mode)||mode===listeningMode||listeningModeBusy)return;
 if(remoteCommand({type:'listening',value:mode}))return;
 listeningModeBusy=true;
 try{
  if(mode==='contest'){
   savedCasualEngine=$('live-engine').value;
   savedCasualBuffer=$('neural-buffer').value;
   savedCasualPacket=$('neural-block').value;
   const neural=savedCasualEngine==='dpdfnet';
   listeningMode='contest';
   if(neural){
    // The neural path's model latency is fixed; the playback buffer is the
    // controllable part. 60 ms absorbs HTTP/Python jitter with the 16 kHz
    // model while keeping the total delay near 70 ms.
    $('neural-buffer').value='60';$('neural-block').value='20';
   }else{
    $('live-engine').value='conventional';
   }
   updateListeningModeButtons();refreshProcessingPanels();
   if(live.playing){
    // A buffer change alone must not rebuild the model: restarting it leaves
    // a half-second hole in the received audio. Only a packet-size change
    // requires a new backend session.
    if(live.activeEngine!==$('live-engine').value || (neural && savedCasualPacket!=='20')){
     await neuralEngineChanged();
    }else{
     fadeLiveOutput(0,35);
     await new Promise(resolve=>setTimeout(resolve,47));
     if(neural && live.neuralNode)live.neuralNode.port.postMessage({type:'buffer',ms:60});
     live.neuralDelayMs=neural?60:live.neuralDelayMs;
     sendLiveSettings();
     fadeLiveOutput(1,45);
    }
   }
  }else{
   listeningMode='casual';updateListeningModeButtons();
   const restore=Array.from($('live-engine').options).some(o=>o.value===savedCasualEngine&&!o.disabled)?savedCasualEngine:'conventional';
   const packetChanged=$('neural-block').value!==savedCasualPacket;
   $('live-engine').value=restore;$('neural-buffer').value=savedCasualBuffer;$('neural-block').value=savedCasualPacket;
   refreshProcessingPanels();
   if(live.playing && (live.activeEngine!==restore || (restore!=='conventional' && packetChanged)))await neuralEngineChanged();
   else if(live.playing){
    fadeLiveOutput(0,35);
    await new Promise(resolve=>setTimeout(resolve,47));
    if(restore!=='conventional' && live.neuralNode)live.neuralNode.port.postMessage({type:'buffer',ms:Number(savedCasualBuffer)});
    if(restore!=='conventional')live.neuralDelayMs=Number(savedCasualBuffer);
    sendLiveSettings();
    fadeLiveOutput(1,60);
   }
  }
  sendLiveSettings();
  if(live.playing)liveSay((listeningMode==='contest'?'Contest low-latency receive':'Casual full enhancement')+' selected.');
 }finally{listeningModeBusy=false;updateListeningModeButtons();}
}
function liveParams(){return {
 enable_blanker:$('enable_blanker').checked,
 enable_notch:$('enable_notch').checked,
 enable_nr:$('enable_nr').checked,
 enable_bandpass:$('enable_bandpass').checked,band_low:Number($('band_low').value),band_high:Number($('band_high').value),band_order:Number($('band_order').value),notch_manual:$('notch_manual').checked,notch_frequency:Number($('notch_frequency').value),
 blank_threshold:Number($('blank_threshold').value),
 blank_max_ms:Number($('blank_max_ms').value),blanker_mode:listeningMode==='contest'?'classic':$('blanker-mode').value,
 notch:Number($('notch').value),
 notch_width:Number($('notch_width').value),
 notch_threshold:Number($('notch_threshold').value),
 nr:Number($('nr').value),nr_method:'spectral',chain_order:chainOrder(),chain_enabled:chainEnabled(),chain_strength:chainStrength(),adaptive_wide_noise:$('adaptive_wide_noise').checked,enable_gate:$('enable_gate').checked,gate_threshold:Number($('gate_threshold').value),gate_depth:Number($('gate_depth').value),gate_hold:Number($('gate_hold').value),gate_release:Number($('gate_release').value),gain:Number($('gain').value),level_match:$('level_match').checked,conventional_rms_mode:$('output-rms-mode').value,
// Shared output stage: a remote page must be able to set these too.
lufs_target:$('lufs_target').checked,audible_target_enabled:$('audible-target-enable').checked,
audible_target_db:Number($('audible-target-db').value),vad_mode:$('vad-mode').value
};}
function processingHighHz(){return Number($('band_high').value);}
function frontEndParams(){return liveParams();}
async function blankerAlgorithmChanged(){
 if(live.playing){fadeLiveOutput(0,28);await new Promise(resolve=>setTimeout(resolve,45));}
 sendLiveSettings();
 if(live.playing)fadeLiveOutput(1,65);
}
function sendLiveSettings(){
 if(!window.__ssbLiveReady||applyingRemoteParams)return;
 if(remotePage()){
  remoteCommand({type:'settings',params:liveParams()});
  return;
 }
 const v3Selected=listeningMode!=='contest' && $('blanker-mode').value==='v3';
 $('blank_threshold').disabled=v3Selected;
 $('blank_max_ms').disabled=v3Selected;
 if(live.neuralNode)live.neuralNode.port.postMessage({type:'frontParameters',params:frontEndParams()});
 if(live.frontNode){live.frontNode.port.postMessage({type:'parameters',params:frontEndParams()});
 
 }

 if(live.node){const params=liveParams();params.enable_bandpass=false;params.enable_blanker=false;params.enable_notch=false;const wantNr=$('enable_nr').checked&&(Object.values(chainEnabled()).some(Boolean)||$('enable_gate').checked);params.low_latency=listeningMode==='contest';params.fast_path=listeningMode==='contest'&&!wantNr;live.node.port.postMessage({type:'parameters',params,bypass:!suppressionOn()});

 }
 setReceiverNotches(autoNotches,combEnabled());
 syncDigitalMonitorAudio();
 postOutputSettings();neuralSettings();drawSpectrum();}
function postOutputSettings(){
 // A remote page has no output worklet: the host owns this stage, so the
 // setting has to travel as a command instead of being posted locally.
 if(remotePage()){sendLiveSettings();return;}
 if(live.outputNode)live.outputNode.port.postMessage({type:'settings',match:$('level_match').checked,mode:$('output-rms-mode').value,gain:Number($('gain').value),bypass:!suppressionOn(),lufsTarget:$('lufs_target').checked,audibleTargetEnabled:$('audible-target-enable').checked,audibleTargetDb:Number($('audible-target-db').value),restoreTaperDb:$('live-engine').value==='conventional'?12:24,restoreFloor:$('live-engine').value==='conventional'?0:.6,finalBandLimit:$('enable_bandpass').checked,finalBandHigh:Number($('band_high').value),finalBandLow:Number($('band_low').value),finalBandOrder:Number($('band_order').value)});
 if(listeningMode!=='contest' && $('vad-mode').value!=='off')startVad();else stopVad();
}
function vadStatus(message){$('vad-status').textContent='VAD: '+message;}
function stopVad(){
 const old=live.vadSession;
 live.node?.port.postMessage({type:'vad_guidance',enabled:false,agreement:0});
 live.outputNode?.port.postMessage({type:'settings',vadEnabled:false,vadGainGuard:false});
 if(!old&&!live.vadStarting)return;
 live.vadGeneration++;live.vadSession=null;live.vadStarting=false;
 if(old)fetch('/api/vad/close',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:old.id})}).catch(()=>{});
 if($('vad-mode').value==='off')vadStatus('baseline detector only.');
}
async function startVad(){
 if(!live.outputNode||live.vadSession||live.vadStarting||live.vadError)return;
 const generation=++live.vadGeneration;
 live.vadStarting=true;vadStatus('starting WebRTC detector…');
 try{
  const resp=await fetch('/api/vad/open',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:$('vad-mode').value,attack_ms:Number($('vad-attack').value),hold_ms:Number($('vad-hold').value),release_ms:Number($('vad-release').value),threshold:Number($('vad-threshold').value)})});
  const info=await resp.json();if(!resp.ok)throw Error(info.error||'Detector unavailable');
  if(generation!==live.vadGeneration||!live.outputNode||$('vad-mode').value==='off'){
    fetch('/api/vad/close',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:info.id})}).catch(()=>{});return;
  }
  live.vadSession={id:info.id,seq:0,busy:false};
  live.outputNode.port.postMessage({type:'settings',vadEnabled:true,vadGainGuard:$('vad-mode').value==='cnn_gru'});
  vadStatus($('vad-mode').value==='cnn_gru'?'CNN-GRU v7 active · conservative no-speech gain guard; no PSD guidance.':'WebRTC active ('+($('vad-mode').value==='dual'?'dual with mild Wiener probe + PSD guidance':'single receiver reference')+'; mode 2).');
 }catch(err){
  if(generation===live.vadGeneration){
   live.vadError=true;
   vadStatus('unavailable: '+err.message+'. Install webrtcvad-wheels in app venv, restart server. Baseline remains active.');
   live.outputNode?.port.postMessage({type:'settings',vadEnabled:false,vadGainGuard:false});
  live.node?.port.postMessage({type:'vad_guidance',enabled:false,agreement:0});
  }
 }finally{if(generation===live.vadGeneration)live.vadStarting=false;}
}
async function processVadAudio(audio){
 const ss=live.vadSession;
 if(!ss||ss.busy)return; // Drop tardy control packets; never queue or delay sound.
 ss.busy=true;
 try{
  const r=await fetch('/api/vad/frame?id='+encodeURIComponent(ss.id)+'&seq='+ss.seq,{
   method:'POST',headers:{'Content-Type':'application/octet-stream'},body:audio});
  const m=await r.json();if(!r.ok)throw Error(m.error||'VAD request failed');
  if(live.vadSession!==ss)return;
  ss.seq++;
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

function setReceiverNotches(notches,solarComb){
 const manual=$('notch_manual').checked;
 const tones=manual?[{freq:Number($('notch_frequency').value),width:Number($('notch_width').value),depth:1,kind:'manual'}]:notches;
 const all=(tones||[]).map(v=>typeof v==='number'?{freq:v,width:8,depth:1,kind:'tone'}:{...v,kind:v.kind||'tone'});
 if($('adjacent_enable').checked)all.push({freq:Number($('adjacent_frequency').value),width:Number($('adjacent_width').value),depth:1,kind:'adjacent'});
 const msg={notches:all,solarComb:!!solarComb&&!manual};
 if(live.frontNode)live.frontNode.port.postMessage({type:'notches',...msg});
 if(live.neuralNode)live.neuralNode.port.postMessage({type:'frontNotches',...msg});
}
function resetBlankerOnNewInput(){
 // Discard learned interference and buffered audio from the previous receiver
 // session before connecting a new live device or recording.
 live.frontNode?.port.postMessage({type:'resetBlanker'});
 live.neuralNode?.port.postMessage({type:'resetBlanker'});
 live.node?.port.postMessage({type:'resetBlanker'});
}
function stopNeuralSession(ss,node){
 if(ss){
  ss.stopped=true;ss.abort.abort();
  fetch('/api/neural/close',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:ss.id})}).catch(()=>{});
 }
 if(node){try{node.disconnect();node.port.close();}catch(e){}}
}
function closeNeuralStream(){
 stopNeuralSession(live.neuralStream,live.neuralNode);
 live.neuralStream=null;live.neuralNode=null;
}
function liveStop(){
 if(live.furnaceTimer){clearInterval(live.furnaceTimer);live.furnaceTimer=null;}
 live.furnaceNotches=[];live.solarNotches=[];
 if(live.fileRec)stopFileRecord(true);
 shareStop();
 if(appMode==='digital')digitalFeedStop();
 stopVad();closeNeuralStream();
 if(live.source){live.requestedStop=true;try{live.source.stop();}catch(e){}try{live.source.disconnect();}catch(e){}live.source=null;}
 if(live.usbSource){try{live.usbSource.disconnect();}catch(e){} live.usbSource=null;}
 if(live.ifNode){try{live.ifNode.disconnect();live.ifNode.port.close();}catch(e){}live.ifNode=null;}
 live.frontMeter=null;
 live.ifMode=null;
 if(live.capture){livePcmStop();api('/api/audio/stop','POST',{}).catch(()=>{});live.capture=null;}
 if(live.frontNode)try{live.frontNode.disconnect();}catch(e){}
 live.frontInputNode=null;
 live.digitalDryConnected=false; // liveStop disconnect() breaks all outgoing edges
 live.dryAnalyserConnected=false;
 if(live.node)try{live.node.disconnect();}catch(e){}
 if(!live.preserveSolarRestart){live.solarTracker.reset();live.furnaceTracker?.reset();autoNotches=[];live.tracks=[];}
 liveProcessedSpectrum=null;if($('neural-continuity'))$('neural-continuity').textContent='Continuity: idle';$('rms-demod').textContent='— dBFS';$('rms-speaker').textContent='— dBFS';setLevelBar('rms-demod-bar',null);setLevelBar('rms-speaker-bar',null);setReceiverNotches([],combEnabled());
 wfSource=null;
 live.playing=false;live.sourceMode=null;live.activeEngine=null;
 syncDigitalMonitorAudio();
 live.pcmQueued=null;live.pcmUnderruns=0;live.pcmDropped=0;live.delaySmoothedMs=null;live.delayTick=null;live.inputTrack=null;live.delayDisplay=null;$('input-delay').textContent='— ms';$('input-delay').title='';
 if($('usb-monitor-start')){$('usb-monitor-start').disabled=false;$('usb-monitor-stop').disabled=true;}
 if($('usb-monitor-status'))$('usb-monitor-status').textContent='Monitor stopped.';
 if($('usb-if-status'))$('usb-if-status').textContent='Automatic IF / AF detection';
 $('live-play').textContent='▶ Play';
 if(live.timer){clearInterval(live.timer);live.timer=null;}
 if(live.scanTimer){clearInterval(live.scanTimer);live.scanTimer=null;}
}
function liveClose(){liveStop();if(live.node)try{live.node.disconnect();}catch(e){};if(live.outputNode)try{live.outputNode.disconnect();live.outputNode.port.close();}catch(e){};if(live.frontNode)try{live.frontNode.disconnect();live.frontNode.port.close();}catch(e){};if(live.analyser)try{live.analyser.disconnect();}catch(e){};if(live.combAnalyser)try{live.combAnalyser.disconnect();}catch(e){};if(live.furnaceAnalyser)try{live.furnaceAnalyser.disconnect();}catch(e){};if(live.procAnalyser)try{live.procAnalyser.disconnect();}catch(e){};
 if(live.dryAnalyser)try{live.dryAnalyser.disconnect();}catch(e){};
 if(live.silent)try{live.silent.disconnect();}catch(e){};
 if(live.ctx){let c=live.ctx;live.ctx=null;c.close().catch(()=>{});}live.digitalNoiseSource=null;live.digitalNoiseSplitter=null;live.digitalDryGain=null;live.digitalNoiseGain=null;live.digitalMonitorGain=null;live.speechMonitorGain=null;live.buffer=null;live.loaded=false;live.node=null;live.frontNode=null;live.frontMeter=null;live.procAnalyser=null;live.dryAnalyser=null;live.outputNode=null;live.outputMeter=null;live.ifCarrierLocked=false;live.ifEstimate=null;live.neuralModuleLoaded=false;live.tracks=[];live.solarTracker.reset();live.furnaceTracker?.reset();live.preserveSolarRestart=false;live.restartIfMode=null;live.position=0;live.fileDuration=0;live.pendingSeekRatio=null;
 $('live-play').disabled=false;$('live-seek').value=0;$('live-seek').disabled=true;$('live-clock').textContent='00:00 / 00:00';liveSpectrum=null;liveProcessedSpectrum=null;autoNotches=[];drawSpectrum();
}
async function resumeLiveContext(){
 if(!live.ctx)return;
 // Without a gesture resume() may never settle; never stall the stream start.
 await Promise.race([live.ctx.resume().catch(()=>{}),new Promise(r=>setTimeout(r,300))]);
}
// Digital modes monitor clean IF-demodulated audio. The speech DSP, RMS AGC,
// speech VAD and compressor were changing the CW envelope and adding harmonics.
// Both monitor paths meet at the existing master mute and remote/spectrum tap.
// Preserve live CW audio fidelity while making the existing receiver filters
// and selected broadband suppressor audible. The decoder continues to tap the
// demodulated input (before any of these stages).
function ensureDigitalDryConnection(){
 if(live.frontNode&&live.digitalDryGain&&!live.digitalDryConnected){
  live.frontNode.connect(live.digitalDryGain);
  live.digitalDryConnected=true;
 }
 // Restore the comparison tap after liveStop() disconnects all outgoing edges.
 if(live.frontNode&&live.dryAnalyser&&!live.dryAnalyserConnected){
  live.frontNode.connect(live.dryAnalyser);
  live.dryAnalyserConnected=true;
 }
}
function syncDigitalNoiseTap(){
 if(!live.digitalNoiseSplitter||!live.digitalNoiseGain)return;
 const engine=live.activeEngine||$('live-engine')?.value;
 const selected=engine==='conventional'?live.node:live.neuralNode;
 if(selected===live.digitalNoiseSource)return;
 if(live.digitalNoiseSource){
  try{live.digitalNoiseSource.disconnect(live.digitalNoiseSplitter);}catch(e){}
 }
 live.digitalNoiseSource=null;
 if(selected){
  selected.connect(live.digitalNoiseSplitter);
  live.digitalNoiseSource=selected;
 }
}
function syncDigitalMonitorAudio(){
 if(!live.ctx||!live.speechMonitorGain||!live.digitalMonitorGain)return;
 ensureDigitalDryConnection(); // restores pre-gain taps after engine or source switch
 syncDigitalNoiseTap();
 const digital=appMode==='digital'&&live.sourceMode==='usb'&&!!live.ifNode;
 const wet=digital&&suppressionOn()&&!!live.digitalNoiseSource&&
           ($('live-engine')?.value!=='conventional'||!!$('enable_nr')?.checked);
 const t=live.ctx.currentTime;
 // The dry path is the shared receiver front-end: bandpass, blanker and
 // notches. The wet path adds the selected broadband suppression engine.
 // Neither path goes through speech RMS matching, AGC or output compression.
 live.digitalDryGain.gain.setTargetAtTime(digital&&!wet?1:0,t,0.008);
 live.digitalNoiseGain.gain.setTargetAtTime(digital&&wet?1:0,t,0.008);
 live.speechMonitorGain.gain.setTargetAtTime(digital?0:1,t,0.008);
 live.digitalMonitorGain.gain.setTargetAtTime(digital?0.7:0,t,0.008);
 live.digitalMonitorActive=digital;
 live.digitalMonitorSuppressed=wet;
}
async function livePrepareAudio(){
 if(live.ctx)return;
 live.ctx=new (window.AudioContext||window.webkitAudioContext)({latencyHint:'interactive',sampleRate:48000});
 if(live.ctx.sampleRate!==48000)throw Error('Neural preview requires a browser AudioContext at 48 kHz');
 if(!live.ctx.audioWorklet)throw Error('This browser does not support AudioWorklet. Try current Safari or Chrome.');
 await live.ctx.audioWorklet.addModule('/live_worklet.js?v=4.5.13-v3');
 await live.ctx.audioWorklet.addModule('/front_end_worklet.js?v=4.5.13-v4');
 await live.ctx.audioWorklet.addModule('/output_worklet.js?v=4.5.13-v6');
 // A page loaded without a gesture starts the context suspended. Keep the
 // stream running and resume playback on the first interaction.
 if(!live.gestureArmed){
  live.gestureArmed=true;
  const resume=()=>{
   if(!live.ctx||live.ctx.state==='running')return;
   live.ctx.resume().then(()=>{
    const el=$('usb-monitor-status');
    if(el)el.textContent=el.textContent.replace(' · click the page to allow playback','');
   }).catch(()=>{});
  };
  document.addEventListener('pointerdown',resume);
  document.addEventListener('keydown',resume);
 }
 live.node=new AudioWorkletNode(live.ctx,'ssb-live-dsp',{outputChannelCount:[2]});
 live.outputNode=new AudioWorkletNode(live.ctx,'ssb-output-rms',{channelCountMode:'explicit',channelCount:2,outputChannelCount:[1]});
 live.outputNode.port.onmessage=e=>{if(e.data?.type==='meter'){live.outputMeter=e.data;showLiveMeters(live.neuralNode?.lastMeter || live.node?.lastMeter || {},!!live.neuralNode);}else if(e.data?.type==='vad_audio'){processVadAudio(e.data.audio);}};
 live.muteGain=live.ctx.createGain();live.muteGain.gain.value=1;live.muted=false;
 live.outputNode.connect(live.matchGain=live.ctx.createGain());live.matchGain.gain.value=1;live.matchLimiter=live.ctx.createDynamicsCompressor();live.matchLimiter.threshold.value=-3;live.matchLimiter.knee.value=0;live.matchLimiter.ratio.value=20;live.matchLimiter.attack.value=0.003;live.matchLimiter.release.value=0.15;
 // The default 2x boost belongs after all matching and before the final
 // safety limiter: suppressors, AGC and the level match keep their settings.
 live.outputBoostGain=live.ctx.createGain();live.outputBoostGain.gain.value=1;live.outputBoostCurrent=1;clearOutputBoostNotice();live.boostCutAt=0;live.boostHot=0;live.outputBoostEngine=null;
 live.matchGain.connect(live.outputBoostGain);live.outputBoostGain.connect(live.matchLimiter);
 live.finalAnalyser=live.ctx.createAnalyser();live.finalAnalyser.fftSize=16384;
 live.finalAnalyser.smoothingTimeConstant=.68;
 live.speechMonitorGain=live.ctx.createGain();live.speechMonitorGain.gain.value=1;
 live.digitalMonitorGain=live.ctx.createGain();live.digitalMonitorGain.gain.value=0;
 live.digitalDryGain=live.ctx.createGain();live.digitalDryGain.gain.value=0;
 live.digitalNoiseGain=live.ctx.createGain();live.digitalNoiseGain.gain.value=0;
 live.digitalNoiseSplitter=live.ctx.createChannelSplitter(2);
 live.digitalNoiseSplitter.connect(live.digitalNoiseGain,0);
 live.digitalDryGain.connect(live.digitalMonitorGain);
 live.digitalNoiseGain.connect(live.digitalMonitorGain);
 live.matchLimiter.connect(live.speechMonitorGain);
 live.speechMonitorGain.connect(live.finalAnalyser);
 live.digitalMonitorGain.connect(live.finalAnalyser);
 // Mute sits after the monitor tap so the laptop can be silent while remote
 // listeners still receive the processed audio.
 live.finalAnalyser.connect(live.muteGain);live.muteGain.connect(live.ctx.destination);
 live.frontNode=new AudioWorkletNode(live.ctx,'ssb-front-end',{outputChannelCount:[1]});
 live.frontNode.port.onmessage=e=>{if(e.data?.type==='meter'){live.frontMeter=e.data;}};
 // The shared receiver front-end retains the operator's bandpass, blanker
 // and notch settings in Digital, without the speech-specific output stage.
 live.frontNode.connect(live.digitalDryGain);
 live.digitalDryConnected=true;
 // Restore verified solar notches when a worklet is recreated by changing enhancement engine.
 if(live.preserveSolarRestart && autoNotches.length)setReceiverNotches(autoNotches,combEnabled());
 // The conventional processor is connected only when it is the selected engine.
 live.node.port.onmessage=e=>{let m=e.data;if(m.type==='meter'){
 if($('live-engine').value!=='conventional')return;
 live.node.lastMeter=m;showLiveMeters(m,false);
 live.dspDelayMs=Number.isFinite(m.latency_ms)?m.latency_ms:null;
 $('live-impulses').textContent='Blanked transients: '+(live.frontMeter?.impulses??0)+' · Spectral attenuation: '+(m.nr_attenuation_db||0).toFixed(1)+' dB · Gate attenuation: '+(m.gate_attenuation_db||0).toFixed(1)+' dB · VAD-protected bins: '+(m.vad_guided_bins||0);
 }};
 live.analyser=live.ctx.createAnalyser();live.analyser.fftSize=16384;live.analyser.smoothingTimeConstant=.78;
 live.silent=live.ctx.createGain();live.silent.gain.value=0;
 live.analyser.connect(live.silent).connect(live.ctx.destination);
 live.combAnalyser=live.ctx.createAnalyser();live.combAnalyser.fftSize=32768;live.combAnalyser.smoothingTimeConstant=.55;live.combAnalyser.connect(live.silent);
 live.furnaceAnalyser=live.ctx.createAnalyser();live.furnaceAnalyser.fftSize=4096;live.furnaceAnalyser.smoothingTimeConstant=.2;live.furnaceAnalyser.connect(live.silent);
 // Compare original audio with the post-suppression worklet output BEFORE
 // the shared RMS/loudness worklet, output makeup, compressor or speaker gain.
 // Use channel 0 only: channel 1 is the dry reference on both engines.
 live.procAnalyser=live.ctx.createAnalyser();
 live.procAnalyser.fftSize=16384;live.procAnalyser.smoothingTimeConstant=.78;
 live.digitalNoiseSplitter.connect(live.procAnalyser,0);
 live.procAnalyser.connect(live.silent);
 // When Digital suppression is off the audible monitor comes directly from
 // the bandpass/blanker/notch front-end, not the suppression worklet.
 live.dryAnalyser=live.ctx.createAnalyser();
 live.dryAnalyser.fftSize=16384;live.dryAnalyser.smoothingTimeConstant=.78;
 live.frontNode.connect(live.dryAnalyser);
 live.dryAnalyserConnected=true;
 live.dryAnalyser.connect(live.silent);
 live.bandHP=live.ctx.createBiquadFilter();live.bandHP.type='highpass';live.bandHP.Q.value=0.7071;
 live.bandLP=live.ctx.createBiquadFilter();live.bandLP.type='lowpass';live.bandLP.Q.value=0.7071;
 live.bandAnalyser=live.ctx.createAnalyser();live.bandAnalyser.fftSize=2048;
 live.procAnalyser.connect(live.bandHP);live.bandHP.connect(live.bandLP);live.bandLP.connect(live.bandAnalyser);live.bandAnalyser.connect(live.silent);
 sendLiveSettings();
}
async function liveEnsure(){
 if(live.loaded)return;
 liveSay('Preparing recording for real-time preview…');
 const r=await fetch('/api/source',{cache:'no-store'});
 if(!r.ok){const e=await r.json().catch(()=>({}));throw Error(e.error||'Load a recording first');}
 const ab=await r.arrayBuffer();
 if(ab.byteLength>80_000_000)throw Error('Live preview is limited to about 40 minutes of 16 kHz mono WAV. Use a shorter excerpt.');
 await livePrepareAudio();
 live.buffer=await live.ctx.decodeAudioData(ab);
 live.loaded=true;$('live-seek').disabled=false;live.position=live.buffer.duration*(live.pendingSeekRatio||0);live.pendingSeekRatio=null;liveUpdateClock();
 liveSay('Ready. Common receiver filters feed conventional or neural enhancement.');
}
async function neuralStart(){
 const engine=$('live-engine').value;
 if(engine==='conventional')return;
 live.neuralDiagnostics=[];
 $('neural-perf').textContent='Initializing '+engine+' (first use may download a model)…';
 if(!live.neuralModuleLoaded){await live.ctx.audioWorklet.addModule('/neural_worklet.js?v=4.5.13-v4');live.neuralModuleLoaded=true;}
 const packetMs=Number($('neural-block').value);
 const session=await api('/api/neural/open','POST',{engine,packet_ms:packetMs,model_variant:'pretrained'});
 const node=new AudioWorkletNode(live.ctx,'ssb-neural-monitor',{
   outputChannelCount:[2],processorOptions:{bufferMs:Number($('neural-buffer').value),packetMs,engine}});
 const ss={id:session.id,engine,modelVariant:'pretrained',packetMs,packetSamples:session.packet_samples,queue:[],active:false,stopped:false,abort:new AbortController(),times:[],roundtrips:[],misses:0};
 live.neuralNode=node;live.neuralStream=ss;
 node.connect(live.outputNode);
 node.onprocessorerror=()=>{
  $('neural-perf').textContent='NEURAL AUDIO WORKLET ERROR: restoring conventional audio.';
  if(live.playing && live.neuralNode===node){$('live-engine').value='conventional';refreshProcessingPanels();neuralEngineChanged();}
  else liveSay('Neural audio worklet stopped before monitoring started.',true);
 };
 node.port.onmessage=e=>{
  const msg=e.data;
  if(msg.type==='chunk'){
   if(ss.stopped)return;
   ss.queue.push(msg);
   if(ss.queue.length>Math.ceil(500/ss.packetMs)){
    $('neural-perf').textContent='NEURAL BACKLOG >500 ms (not a model crash). Processing cannot keep up with live audio; original receiver audio remains audible. Try 30 or 40 ms blocks or a lighter engine.';
    ss.stopped=true;ss.abort.abort();fetch('/api/neural/close',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:ss.id})}).catch(()=>{});return;
   }
   neuralPump(ss,node);
  }else if(msg.type==='monitor'){
   if(live.neuralNode!==node)return;
   live.neuralNode.lastMeter=msg;showLiveMeters(msg,true);
   ss.misses=msg.missing;live.neuralDelayMs=Number.isFinite(msg.delayMs)?msg.delayMs:live.neuralDelayMs;
   // A slow diagnostic side-channel, independent of the real-time audio thread.
   // Cumulative counters support comparisons at 120/240/1200 ms buffering.
   if(!live.neuralDiagnostics)live.neuralDiagnostics=[];
   live.neuralDiagnostics.push({
    timestamp:new Date().toISOString(),engine:ss.engine,packet_ms:ss.packetMs,
    buffer_ms:msg.delayMs,received_packets:msg.receivedPackets,
    late_packets:msg.latePackets,late_samples:msg.lateSamples,
    missed_samples:msg.missingSamples,played_samples:msg.playedSamples,
    missing_pct:Number(msg.missingSamplePct||0).toFixed(4),dropout_runs:msg.dropoutRuns,
    http_p95_ms:ss.roundtrips.length?ss.roundtrips.slice().sort((a,b)=>a-b)[Math.ceil(ss.roundtrips.length*.95)-1].toFixed(2):'',
    inference_latest_ms:ss.times.length?ss.times.at(-1).toFixed(2):'',
    queue_depth:ss.queue.length,model_input_peak_dbfs:msg.inputPeakDb,
    input_guard_atten_db:msg.inputGuardDb,
    dry_alignment_ms:msg.alignment_ms,
    vad_mode:$('vad-mode').value,
    vad_fraction:live.outputMeter?.vad_fraction??'',
    vad_age_ms:live.outputMeter?.vad_age_ms??'',
    speech_active:live.outputMeter?.speech_active??'',
    output_gain_db:live.outputMeter?.rms_gain_db??''
   });
   if(live.neuralDiagnostics.length>7200)live.neuralDiagnostics.shift();
   if($('dpdf-input-guard').checked && engine==='dpdfnet')
    $('dpdf-guard-status').textContent='Input peak conditioner: current attenuation '+Number(msg.inputGuardDb).toFixed(1)+' dB · soft-knee samples '+msg.inputGuardSoftSamples;
   if(live.sourceMode==='usb')$('usb-monitor-status').textContent='Live input: '+msg.inputPeakDb+' dBFS peak (approx.)';
   if($('neural-continuity'))$('neural-continuity').textContent=
    'Neural packet delivery: '+msg.latePackets+'/'+msg.receivedPackets+' late · playback missing '+Number(msg.missingSamplePct).toFixed(2)+'% of samples after first second · '+msg.dropoutRuns+' dropout intervals'+
    ' · HTTP p95 '+(ss.roundtrips.length?ss.roundtrips.slice().sort((a,b)=>a-b)[Math.ceil(ss.roundtrips.length*.95)-1].toFixed(1):'?')+' ms / '+ss.packetMs+' ms packet duration'+
    ' · buffer '+msg.delayMs+' ms. Missing samples can create audible artifacts.';
   if(msg.missing>0)$('neural-perf').textContent='Warning: '+msg.missing+'/'+msg.checked+' neural blocks missing ('+(100*msg.missing/Math.max(1,msg.checked)).toFixed(2)+'%) · inference '+(ss.times.length?ss.times.at(-1).toFixed(1):'?')+' / '+ss.packetMs+' ms · increase A/B buffer if persistent';
  }
 };
 sendLiveSettings();
 $('neural-continuity').textContent='Neural packet delivery: waiting for playback data';
 $('neural-perf').textContent='Streaming '+session.model+' · '+packetMs+' ms blocks · buffer '+$('neural-buffer').value+' ms';
 live.neuralDelayMs=Number($('neural-buffer').value);
 $('live-impulses').textContent='Neural processing active';
}
function exportNeuralDiagnostics(){
 const rows=live.neuralDiagnostics||[];
 if(!rows.length){liveSay('No neural packet measurements yet. Start the receiver and collect a few seconds.',true);return;}
 const cols=Object.keys(rows[0]);
 const q=v=>'"'+String(v??'').replaceAll('"','""')+'"';
 const csv=[cols.map(q).join(','),...rows.map(r=>cols.map(k=>q(r[k])).join(','))].join('\r\n')+'\r\n';
 const a=document.createElement('a'),url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
 a.href=url;a.download='ssb_neural_diagnostics_'+new Date().toISOString().replace(/[:.]/g,'-')+'.csv';
 document.body.append(a);a.click();a.remove();URL.revokeObjectURL(url);
}
async function neuralPump(ss,node){
 if(ss.active || ss.stopped)return;
 ss.active=true;
 try{
  while(ss.queue.length && !ss.stopped){
   const chunk=ss.queue.shift();
   const seq=ss.nextSeq||0;
   const sendStart=performance.now();
   let response;
   for(let attempt=0;attempt<2;attempt++){
     try{
       response=await fetch('/api/neural/frame?id='+encodeURIComponent(ss.id)+'&seq='+seq,{
         method:'POST',headers:{'Content-Type':'application/octet-stream'},body:chunk.audio,signal:ss.abort.signal
       });
       break;
     }catch(e){
       if(ss.stopped || ss.abort.signal.aborted)throw e;
       if(attempt===1)throw Error('Neural packet '+seq+' lost its network connection after retry: '+e.message+'. Check the Python Terminal log.');
       // Retry the SAME sequence. Server caches the previous result, so an
       // interrupted reply cannot advance the recurrent model twice.
     }
   }
   if(!response.ok){const j=await response.json().catch(()=>({}));throw Error(j.error||'Neural inference HTTP '+response.status);}
   const result=await response.arrayBuffer();
   const roundtrip=performance.now()-sendStart;
   if(result.byteLength!==ss.packetSamples*4)throw Error('Neural packet length mismatch');
   const elapsed=Number(response.headers.get('X-Inference-Ms'));
   if(Number.isFinite(elapsed)){
    ss.times.push(elapsed);if(ss.times.length>50)ss.times.shift();
    ss.roundtrips.push(roundtrip);if(ss.roundtrips.length>50)ss.roundtrips.shift();
    const mean=ss.times.reduce((a,b)=>a+b,0)/ss.times.length;
    const wall=ss.roundtrips.reduce((a,b)=>a+b,0)/ss.roundtrips.length;
    const change=Number(response.headers.get('X-Neural-Change-Pct'));
    const rms=Number(response.headers.get('X-Neural-Output-Rms-Db'));
    const modelPeakText=response.headers.get('X-Neural-Model-Peak-Db');
    const modelPeak=modelPeakText===null?null:Number(modelPeakText);
    const neuralPeakStatus=modelPeak===null?'':' · model peak '+modelPeak.toFixed(1)+' dBFS'+(modelPeak>0?' (above full scale; final limiter handles it)':'');
    if(ss.misses===0)$('neural-perf').textContent='Model '+elapsed.toFixed(1)+' ms · avg '+mean.toFixed(1)+' ms · HTTP avg '+wall.toFixed(1)+' ms / '+ss.packetMs+' ms deadline · queued '+ss.queue.length+' · model waveform change '+(Number.isFinite(change)?change.toFixed(1)+'%':'?')+' · model output '+(Number.isFinite(rms)?rms.toFixed(1)+' dBFS':'?')+neuralPeakStatus+' · '+(wall<ss.packetMs?'real-time throughput OK':'TOO SLOW');
   }
   ss.nextSeq=seq+1;
   if(!ss.stopped && live.neuralStream===ss)node.port.postMessage({type:'result',start:chunk.start,audio:result},[result]);
  }
 }catch(e){
  if(!ss.stopped){ss.stopped=true;fetch('/api/neural/close',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:ss.id})}).catch(()=>{});$('neural-perf').textContent='NEURAL STREAM FAILED (request '+(ss.nextSeq||0)+', engine '+ss.engine+'): '+e.message;liveSay('Neural stream failed; original audio continues; fallback is NOT neural processed. '+e.message,true);}
 }finally{ss.active=false;}
}
let usbManualDevice = false;
function usbManualChoice(){
 usbManualDevice=!!$('usb-monitor-device').value;
 const el=$('usb-monitor-device'),name=el.selectedOptions[0]?.text||'';
 if(usbManualDevice){localStorage.setItem('ssbLastInputDevice',el.value);if(name)localStorage.setItem('ssbLastInputDeviceName',name);}
 $('usb-auto-label').textContent=name||'system default';
 if($('tabusb').checked&&!live.playing)sourceLabel(inputDeviceLabel(name));
}
async function usbAutomaticChoice(){usbManualDevice=false;$('usb-monitor-device').value='';localStorage.removeItem('ssbLastInputDevice');localStorage.removeItem('ssbLastInputDeviceName');await usbDevices();}
function preferredRadio(items){return items.find(d=>/\bUSB Audio CODEC\b/i.test(d.name)) || items.find(d=>/IC[- ]?7300/i.test(d.name)) || items.find(d=>/USB PnP/i.test(d.name));}
// Input devices come from the Python side; capture never touches the browser.
async function usbDevices(force=false){
 const el=$('usb-monitor-device');
 if(!force && Date.now()-usbDevicesAt<5000 && el.options.length>1)return el.options.length-1;
 const previous=el.value;
 try{
  const r=await api('/api/audio/devices');
  const items=r.devices||[];
  el.innerHTML='';el.add(new Option('Auto-detect USB audio / system default',''));
  for(const d of items)el.add(new Option(d.name,String(d.id)));
  const radio=preferredRadio(items);
  const savedName=localStorage.getItem('ssbLastInputDeviceName');
  const savedItem=savedName?items.find(d=>d.name===savedName):null;
  const has=id=>items.some(d=>String(d.id)===String(id));
  if(usbManualDevice && has(previous))el.value=previous;
  else {if(usbManualDevice && !has(previous))usbManualDevice=false;
   el.value=savedItem?String(savedItem.id):String(radio?radio.id:'');
  }
  $('usb-auto-label').textContent=el.selectedOptions[0]?.text||'system default';if($('tabusb').checked&&!live.playing)sourceLabel(inputDeviceLabel(el.selectedOptions[0]?.text));
  usbDevicesAt=Date.now();
  return items.length;
 }catch(e){$('usb-monitor-status').textContent='Cannot enumerate audio inputs: '+e.message;return null;}
}
async function rescanAudioInputs(){
 const btn=$('usb-rescan'),status=$('usb-monitor-status');
 if(btn)btn.disabled=true;
 if(status)status.textContent='Scanning audio inputs…';
 const restart=!!live.playing;
 try{
  if(restart)liveStop();
  try{await api('/api/audio/reset','POST',{});}catch(e){}
  const found=await usbDevices(true);
  if(restart)await usbStart();
  if(status&&!restart&&found!==null)status.textContent=found?('Audio inputs rescanned: '+found+(found===1?' device':' devices')):'No audio input devices found.';
 }catch(e){if(status)status.textContent='Audio input rescan failed: '+e.message;}
 finally{if(btn)btn.disabled=false;}
}
async function applyUsbDevice(){
 usbManualDevice=true;
 const sel=$('usb-monitor-device');
 const id=sel.value;
 const name=sel.selectedOptions[0]?.text||'';
 const details=$('usb-device-details');if(details)details.open=false;
 if(remotePage()){
  // Capture devices belong to the host machine; ask it to switch and label the
  // choice here, without opening anything on this device.
  remoteCommand({type:'audio_device',id,name});
  $('usb-auto-label').textContent=name||'system default';
  liveSay('Asking the host to capture from '+(name||'the system default')+'…');
  return;
 }
 if(id)localStorage.setItem('ssbLastInputDevice',id);
 if(name)localStorage.setItem('ssbLastInputDeviceName',name);
 if(live.playing){liveStop();await usbStart();}
 else usbManualChoice();
}
async function usbStart(){
 // Capture devices belong to the host machine; a remote page can only ask.
 if(remotePage()){
  remoteCommand({type:'transport',action:'play',prefer:'usb'});
  $('usb-monitor-status').textContent='Starting host audio…';
  liveSay('Starting the audio input on the host…');
  return;
 }
 if(live.playing)liveStop();
 try{await api('/api/digital/stop','POST');}catch(e){}
 const btn=$('usb-monitor-start');if(btn)btn.disabled=true;
 let cap=null;
 try{
  const selectedName=$('usb-monitor-device').selectedOptions[0]?.text||'';
  let requested=usbManualDevice?$('usb-monitor-device').value:'';
  let requestedName=usbManualDevice?selectedName:(localStorage.getItem('ssbLastInputDeviceName')||'');
  $('usb-monitor-status').textContent='Starting audio input…';
  try{
   cap=await api('/api/audio/start','POST',{device:requested===''?null:Number(requested),name:requestedName||null});
  }catch(err){
   // A remembered device outlives the hardware: never let that stop capture.
   if(requested===''&&!requestedName)throw err;
   localStorage.removeItem('ssbLastInputDevice');localStorage.removeItem('ssbLastInputDeviceName');
   usbManualDevice=false;requested='';requestedName='';
   $('usb-monitor-status').textContent='Remembered input unavailable ('+err.message+'); using the system default…';
   cap=await api('/api/audio/start','POST',{device:null,name:null});
  }
  await usbDevices(true).catch(()=>{});
  await livePrepareAudio();await resumeLiveContext();
  if($('live-engine').value!=='conventional')await neuralStart();
  await live.ctx.audioWorklet.addModule('/pcm_source_worklet.js?v=2');
  live.usbSource=new AudioWorkletNode(live.ctx,'pcm-source',{numberOfInputs:0,outputChannelCount:[1]});
  live.usbSource.port.onmessage=e=>{
    if(e.data?.type!=='state')return;
    live.pcmQueued=e.data.queued;
    live.pcmUnderruns=e.data.underruns||0;
    live.pcmDropped=e.data.droppedBlocks||0;
    const el=$('usb-monitor-status');
    if(el&&(live.pcmUnderruns||live.pcmDropped)){
      const base=el.textContent.split(' · PCM ')[0];
      el.textContent=base+' · PCM '+(live.pcmQueued*1024/48).toFixed(0)+
        ' ms · underruns '+live.pcmUnderruns+' · stale blocks '+live.pcmDropped;
    }
  };
  live.capture={device:cap.device,name:cap.name,abort:null};
  livePcmStart(live.usbSource);
  await live.ctx.audioWorklet.addModule('/if_demod_worklet.js?v=3.36');
  live.ifNode=new AudioWorkletNode(live.ctx,'ssb-if-auto',{outputChannelCount:[1]});
  if(live.ifCarrier)try{live.ifNode.port.postMessage({type:'carrier',hz:live.ifCarrier});}catch(e){}
  live.ifAutoSide=null;
  try{live.ifNode.port.postMessage({type:'sideband',side:effectiveIfSide()});}catch(e){}
  live.ifMode=live.preserveSolarRestart?(live.restartIfMode||'detecting'):'detecting';
  const forcedIf=$('if-mode-btn')?.dataset.mode==='af'?'af':'if';
  setIfMode(forcedIf);
  live.ifNode.port.onmessage=e=>{
    const d=e.data;
    if(d.type!=='input-mode' || live.sourceMode!=='usb')return;
    const priorMode=live.ifMode;const changed=priorMode!==d.mode;
    if(['af','if'].includes(d.mode)){live.ifMode=d.mode;updateIfStatus();}
    if(changed && ['if','af'].includes(d.mode) && ['if','af'].includes(priorMode)){
      // An actual AF/IF mode change invalidates audio-frequency notch positions.
      live.solarTracker.reset();live.furnaceTracker?.reset();live.tracks=[];live.solarNotches=[];live.furnaceNotches=[];autoNotches=[];
      live.snrValue=null;live.snrShown=null;live.snrHist=null;live.snrLastAt=null;
      setReceiverNotches([],combEnabled());
    }
  };
  // Raw input spectrum for IF carrier estimation (before demodulation).
  live.ifAnalyser=live.ctx.createAnalyser();live.ifAnalyser.fftSize=32768;live.ifAnalyser.smoothingTimeConstant=.5;
  // Preserve the configured IF centre. Clearing it here broke subsequent
  // restarts/sideband changes and treated 12 kHz as an untracked guess.
  live.usbSource.connect(live.ifAnalyser);live.ifAnalyser.connect(live.silent);
  // The decoder is BEFORE both algorithms and BEFORE the analyser. Therefore
  // Original/Processed A/B refers to *demodulated* audio, not raw 12k IF.
  resetBlankerOnNewInput();
  live.usbSource.connect(live.ifNode);
  // Digital audio uses the receiver front-end, optionally followed by
  // broadband suppression. CW decoder still taps live.ifNode directly.
  ensureDigitalDryConnection();
  attachProcessingSource(live.ifNode);
  if(live.neuralNode)live.neuralNode.port.postMessage({type:'activate'});
  live.started=live.ctx.currentTime;live.position=0;live.playing=true;live.sourceMode='usb';live.activeEngine=$('live-engine').value;
  syncDigitalMonitorAudio();shareStart();syncFurnaceTimer();
  live.timer=setInterval(liveUpdateClock,100);live.scanTimer=setInterval(liveScan,100);
  if($('usb-monitor-stop'))$('usb-monitor-stop').disabled=false;stream=null;
  sendLiveSettings();
  if(live.preserveSolarRestart && autoNotches.length)setReceiverNotches(autoNotches,combEnabled());
  live.preserveSolarRestart=false;live.restartIfMode=null;
  if(cap.device!=null)localStorage.setItem('ssbLastInputDevice',String(cap.device));
  if(cap.name)localStorage.setItem('ssbLastInputDeviceName',String(cap.name));
  const label=cap.name||$('usb-monitor-device').selectedOptions[0]?.text||'Default input';currentLiveLabel=inputDeviceLabel(label);sourceLabel(currentLiveLabel);
  $('usb-monitor-status').textContent='Monitoring '+label+' · AF/IF detection active. Use wired headphones.';
  if(appMode==='digital')digitalFeedStart();
  if(Number.isFinite(live.rigHz))applyRadioSideband(live.rigHz);
  playButtonLabel();
  fadeLiveOutput(1,85);
  if(live.ctx.state==='running')liveSay('Monitoring '+$('live-engine').selectedOptions[0].text+'.');
  else {$('usb-monitor-status').textContent+=' · click the page to allow playback';liveSay('Live input is running; click anywhere on the page to allow audio playback.');}
 }catch(e){
  if(live.capture){livePcmStop();api('/api/audio/stop','POST',{}).catch(()=>{});live.capture=null;}
  liveStop();
  const why=(e?.name?e.name+(e?.message?': '+e.message:''):'')||e?.message||'the browser refused audio input; allow the microphone and check the radio device';
  liveSay('USB monitor failed: '+why,true);
  $('usb-monitor-status').textContent='Live input failed: '+why+(e?.name==='NotAllowedError'?' — allow the microphone for this page in the browser’s site permissions.':'');
 }finally{if(btn)btn.disabled=live.playing&&live.sourceMode==='usb';}
}
// Live PCM arrives from the Python capture as one chunked HTTP stream; blocks are
// handed to the pcm-source worklet slightly ahead of the audio clock.
async function livePcmStart(node){
 livePcmStop();
 const ac=new AbortController();
 if(live.capture)live.capture.abort=ac;
 let resp;
 try{resp=await fetch('/api/audio/stream',{signal:ac.signal,cache:'no-store'});}
 catch(e){if(!ac.signal.aborted)msg('Capture stream failed: '+e.message,true);return;}
 if(!resp.ok||!resp.body){msg('Capture stream failed: HTTP '+resp.status,true);return;}
 const reader=resp.body.getReader();
 let tail=new Uint8Array(0);
 try{
  for(;;){
   const chunk=await reader.read();
   if(chunk.done)break;
   const value=chunk.value;
   const all=new Uint8Array(tail.length+value.length);
   all.set(tail);all.set(value,tail.length);
   const usable=all.length-(all.length%4096);
   for(let o=0;o<usable;o+=4096){
    const block=new Float32Array(1024);
    block.set(new Float32Array(all.buffer,all.byteOffset+o,1024));
    node.port.postMessage({type:'pcm',buffer:block.buffer},[block.buffer]);
   }
   tail=all.slice(usable);
  }
 }catch(e){/* aborted or the page is closing */}
}
function livePcmStop(){
 const c=live.capture;
 if(c&&c.abort){try{c.abort.abort();}catch(e){}c.abort=null;}
}
function usbStop(){
 if(remotePage()){remoteCommand({type:'transport',action:'stop'});liveSay('Stopping the host audio input…');return;}
 if(live.sourceMode==='usb'){liveStop();liveSay('Live input stopped.');}
}
function liveElapsed(){if(live.sourceMode==='usb')return live.ctx?live.ctx.currentTime-live.started:0;return live.playing&&live.ctx&&live.buffer?Math.min(live.buffer.duration,live.position+live.ctx.currentTime-live.started):live.position;}
function audioDelayBreakdown(){
 if(!live.playing||!live.ctx)return null;
 const dsp=live.activeEngine==='conventional'?live.dspDelayMs:live.neuralDelayMs;
 if(dsp==null||!Number.isFinite(dsp))return null;
 const c=live.ctx;
 const output=1000*((Number(c.baseLatency)||0)+(Number(c.outputLatency)||0));
 // Capture runs in the app process now; the page cannot see its latency.
 const rawCapture=NaN;
 const captureKnown=false;
 const capture=0;
 const pcmQueue=live.sourceMode==='usb'?Math.max(0,(live.pcmQueued??2))*1024/48000*1000:0;
 const blankerDelay=$('enable_blanker').checked&&listeningMode!=='contest'&&$('blanker-mode').value==='v3'?12:0;
 return {dsp,blankerDelay,pcmQueue,output,capture,captureKnown,
   total:Math.max(0,dsp+blankerDelay+pcmQueue+output+capture),
   live:live.sourceMode==='usb'};
}
function showAudioDelay(){
 const b=audioDelayBreakdown(),el=$('input-delay');
 if(!b){el.textContent='— ms';el.title='';live.delayDisplay=null;return;}
 const t=performance.now(),prev=live.delayTick;
 const a=prev==null?1:1-Math.exp(-Math.max(0,t-prev)/2000);
 live.delaySmoothedMs=live.delaySmoothedMs==null?b.total:live.delaySmoothedMs+a*(b.total-live.delaySmoothedMs);
 live.delayTick=t;
 el.textContent=(b.live&&!b.captureKnown?'≥ ':'≈ ')+Math.round(live.delaySmoothedMs)+' ms';
 el.title='Total '+(b.live?'capture':'source')+' → speaker: processing/buffer '+Math.round(b.dsp)+' ms'+
   (b.blankerDelay?' + blanker '+b.blankerDelay+' ms':'')+
   (b.pcmQueue?' + PCM buffer '+Math.round(b.pcmQueue)+' ms':'')+' + browser output '+Math.round(b.output)+' ms'+
   (b.live?(b.captureKnown?' + capture '+Math.round(b.capture)+' ms':' + capture latency not reported by the browser'):'')+
   '. Neural playback delay includes the model and HTTP arrival time; OS/DAC/headphone delay is not included.';
 // Only the host can measure this; a remote page mirrors these strings.
 live.delayDisplay={ms:Math.round(live.delaySmoothedMs),text:el.textContent,title:el.title};
}
function liveUpdateClock(){showAudioDelay();if(live.sourceMode==='usb')return;
 if(!live.buffer)return;
 const now=liveElapsed();$('live-seek').value=Math.round(1000*now/Math.max(.001,live.buffer.duration));
 $('live-clock').textContent=fmtTime(now)+' / '+fmtTime(live.buffer.duration);
}
async function livePlay(){
 // On a remote page Play is a transport command for the host pipeline; playing
 // a local copy would bypass the processed radio audio entirely.
 if(remotePage()){
  const usb=live.sourceMode==='usb';
  if(hostPlaying&&usb){
   if(!remoteOn)remoteStart();
   remoteMuteToggle();
   return;
  }
  remoteCommand({type:'transport',action:hostPlaying?'stop':'play',prefer:usb?'usb':'file'});
  if(!remoteOn)remoteStart();
  return;
 }
 if(live.sourceMode==='usb'){
  if(live.playing){toggleMute();return;}
  await usbStart();return;
 }
 if(live.playing){if(live.sourceMode==='file')live.position=liveElapsed();liveStop();liveSay('Preview stopped.');return;}
 try{
  $('live-play').disabled=true;
  await liveEnsure();await live.ctx.resume();
  if($('live-engine').value!=='conventional')await neuralStart();
  if(live.position>=live.buffer.duration-.04)live.position=0;
  resetBlankerOnNewInput();
  live.source=live.ctx.createBufferSource();live.source.buffer=live.buffer;
  attachProcessingSource(live.source);
  live.started=live.ctx.currentTime;live.playing=true;live.sourceMode='file';live.activeEngine=$('live-engine').value;live.requestedStop=false;
  syncDigitalMonitorAudio();shareStart();syncFurnaceTimer();
  let source=live.source;
  source.onended=()=>{if(live.source!==source)return;
   const manual=live.requestedStop;
   if(!manual){const wait=live.neuralNode?Number($('neural-buffer').value)+150:0;setTimeout(()=>{if(live.source===source){live.position=live.buffer.duration;liveStop();liveUpdateClock();$('live-play').textContent='▶ Play';}},wait);}
  };
  sendLiveSettings();
  if(live.preserveSolarRestart && autoNotches.length)setReceiverNotches(autoNotches,combEnabled());
  live.preserveSolarRestart=false;live.restartIfMode=null;
  if(live.neuralNode)live.neuralNode.port.postMessage({type:'activate'});
  live.source.start(0,live.position);
  if(appMode==='digital')digitalFeedStart();
  live.timer=setInterval(liveUpdateClock,100);
  live.scanTimer=setInterval(liveScan,100);
  fadeLiveOutput(1,85);
  liveSay('Streaming recording via '+$('live-engine').selectedOptions[0].text+'. Switch suppression on / off for A/B.');
 }catch(e){liveSay('Live preview error: '+e.message,true);liveStop();}
 finally{$('live-play').disabled=false;$('live-play').textContent=live.playing?'Ⅱ Pause':'▶ Play';}
}
function liveSeek(v){if(!live.buffer){if(live.fileDuration){live.pendingSeekRatio=Number(v)/1000;$('live-clock').textContent=fmtTime(live.fileDuration*live.pendingSeekRatio)+' / '+fmtTime(live.fileDuration);}return;}
 let was=live.playing;
 live.position=live.buffer.duration*Number(v)/1000;
 if(was){liveStop();livePlay();}else liveUpdateClock();
}
function suppressionOn(){return suppressionEnabled;}
function playButtonLabel(){
 const el=$('live-play');if(!el)return;
 const liveAudio=live.sourceMode==='usb';
 el.textContent=liveAudio?(live.muted?'Unmute':'Mute'):(live.muted?'▶ Play':'Ⅱ Pause');
 el.setAttribute('aria-label',liveAudio?(live.muted?'Unmute live audio':'Mute live audio'):(live.playing?'Pause':'Play'));
}
function toggleMute(){
 if(!live.ctx||!live.muteGain)return;
 live.muted=!live.muted;
 live.muteGain.gain.setTargetAtTime(live.muted?0:1,live.ctx.currentTime,0.02);
 playButtonLabel();
}
async function toggleRecord(){
 const b=$('live-record');
 if(live.fileRec||live.sourceMode==='file'){toggleFileRecord();return;}
 if(b.dataset.recording==='1'){
  await recordStop();
  b.dataset.recording='0';b.textContent='● Record';
  return;
 }
 try{
  let dev=$('device').value;if(!/^\d+$/.test(dev)){await devices();dev=$('device').value;}
  if(!/^\d+$/.test(dev))throw Error('No capture device selected. Scan devices and choose the radio input.');
  const r=await api('/api/record/start','POST',{device:Number(dev)});
  b.dataset.recording='1';b.textContent='■ Stop record';
  msg('Recording to '+r.file);
 }catch(e){msg('Record failed: '+e.message,true);}
}
function liveSuppressionChanged(){
 const bypass=!suppressionOn();
 const version=++bypassRevision;
 if(!live.playing||!live.outputNode){sendLiveSettings();return;}
 // Old-model AGC must not amplify the reference when switching A/B.
 // Crossfade through zero before clearing its learned level, and back out.
 fadeLiveOutput(0,45);
 setTimeout(()=>{
  if(version!==bypassRevision||!live.playing)return;
  live.outputNode.port.postMessage({type:'reset_matching'});
  sendLiveSettings();
  fadeLiveOutput(1,85);
 },55);
 liveSay(bypass?'BASELINE: receiver filters only; level restored to reference.':'PROCESSED: enhancement active; RMS matching recalibrating.');
}
// Detect stable peaks in ORIGINAL input with independent 32768-point (~1.46 Hz)
// FFT. The display can retain its faster 16384-point FFT; no audio buffering is added.
// Record the measured notch positions independently of enhancement/A-B state.
// Compact one-second log, plus lock/hold state changes for diagnosing dropouts.
