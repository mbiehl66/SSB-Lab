function setReceiverNotches(notches,solarComb){
 const manual=$('enable_notch').checked&&$('notch_manual').checked;
 const tones=[...(notches||[]),...(manual?[{freq:Number($('notch_frequency').value),width:Number($('notch_width').value),depth:1,kind:'manual'}]:[])];
 const all=(tones||[]).map(v=>typeof v==='number'?{freq:v,width:8,depth:1,kind:'tone'}:{...v,kind:v.kind||'tone'});
 if($('adjacent_enable').checked)all.push({freq:Number($('adjacent_frequency').value),width:Number($('adjacent_width').value),depth:1,kind:'adjacent'});
 const msg={notches:all,solarComb:!!solarComb};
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
  ss.stopping=true;ss.stopped=true;ss.worker?.terminate();
  fetch('/api/neural/close',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:ss.id})}).catch(()=>{});
 }
 if(node){try{node.disconnect();node.port.close();}catch(e){}}
}
function closeNeuralStream(){
 stopNeuralSession(live.neuralStream,live.neuralNode);
 live.neuralStream=null;live.neuralNode=null;
}
let audioStopPending=Promise.resolve();
function requestAudioStop(){
 audioStopPending=audioStopPending.catch(()=>{}).then(()=>api('/api/audio/stop','POST',{}));
 audioStopPending.catch(()=>{});
 return audioStopPending;
}
function liveStop(){
 stopRxOutput();
 if(live.furnaceTimer){clearInterval(live.furnaceTimer);live.furnaceTimer=null;}
 if(live.notchTimer){clearInterval(live.notchTimer);live.notchTimer=null;}live.generalNotches=[];
 live.furnaceNotches=[];live.solarNotches=[];
 if(live.fileRec)stopFileRecord(true);
 shareStop();
 if(appMode==='digital')digitalFeedStop();
 stopVad();closeNeuralStream();
 if(live.source){live.requestedStop=true;try{live.source.stop();}catch(e){}try{live.source.disconnect();}catch(e){}live.source=null;}
 if(live.usbSource){try{live.usbSource.disconnect();live.usbSource.port.close();}catch(e){} live.usbSource=null;}live.pcmQueuedSamples=null;live.pcmUnderruns=0;live.pcmDropped=0;
 if(live.ifNode){try{live.ifNode.disconnect();live.ifNode.port.close();}catch(e){}live.ifNode=null;}
 live.frontMeter=null;
 live.ifMode=null;updateIfStatus();
 if(live.capture){livePcmStop();requestAudioStop();live.capture=null;}
 if(live.frontNode)try{live.frontNode.disconnect();}catch(e){}
 if(live.node)try{live.node.disconnect();}catch(e){}
 if(!live.preserveSolarRestart){live.solarTracker.reset();live.furnaceTracker?.reset();autoNotches=[];live.tracks=[];}
 clearSnrMeter();liveProcessedSpectrum=null;liveSpectrum=null;if($('neural-continuity'))$('neural-continuity').textContent='Continuity: idle';$('rms-demod').textContent='— dBFS';$('rms-speaker').textContent='— dBFS';setLevelBar('rms-demod-bar',null);setLevelBar('rms-speaker-bar',null);setReceiverNotches([],combEnabled());
 wfSource=null;
 live.neuralFailure='';neuralQuickStatus();live.playing=false;live.sourceMode=null;live.activeEngine=null;live.delaySmoothedMs=null;live.delayTick=null;live.inputTrack=null;live.delayDisplay=null;$('input-delay').textContent='— ms';$('input-delay').title='';
 if($('usb-monitor-start')){$('usb-monitor-start').disabled=false;$('usb-monitor-stop').disabled=true;}
 if($('usb-monitor-status'))$('usb-monitor-status').textContent='Monitor stopped.';
 if($('usb-if-status'))$('usb-if-status').textContent='Automatic IF / AF detection';
 $('live-play').textContent='▶ Play';
 if(live.timer){clearInterval(live.timer);live.timer=null;}
 if(live.scanTimer){clearInterval(live.scanTimer);live.scanTimer=null;}
}
function liveClose(){liveStop();if(live.node)try{live.node.disconnect();}catch(e){};if(live.outputNode)try{live.outputNode.disconnect();live.outputNode.port.close();}catch(e){};if(live.frontNode)try{live.frontNode.disconnect();live.frontNode.port.close();}catch(e){};if(live.analyser)try{live.analyser.disconnect();}catch(e){};if(live.combAnalyser)try{live.combAnalyser.disconnect();}catch(e){};if(live.furnaceAnalyser)try{live.furnaceAnalyser.disconnect();}catch(e){};if(live.procAnalyser)try{live.procAnalyser.disconnect();}catch(e){};
 if(live.silent)try{live.silent.disconnect();}catch(e){};
 if(live.ctx){let c=live.ctx;live.ctx=null;c.close().catch(()=>{});}live.buffer=null;live.loaded=false;live.node=null;live.frontNode=null;live.frontMeter=null;live.outputNode=null;live.outputMeter=null;live.ifCarrierLocked=false;live.ifEstimate=null;live.neuralModuleLoaded=false;live.tracks=[];live.solarTracker.reset();live.furnaceTracker?.reset();live.preserveSolarRestart=false;live.restartIfMode=null;live.position=0;live.fileDuration=0;live.pendingSeekRatio=null;
 $('live-play').disabled=false;$('live-seek').value=0;$('live-seek').disabled=true;$('live-clock').textContent='00:00 / 00:00';liveSpectrum=null;liveProcessedSpectrum=null;autoNotches=[];drawSpectrum();
}
async function resumeLiveContext(){
 if(!live.ctx)return;
 // Without a gesture resume() may never settle; never stall the stream start.
 await Promise.race([live.ctx.resume().catch(()=>{}),new Promise(r=>setTimeout(r,300))]);
}
async function livePrepareAudio(){
 if(live.ctx)return;
 live.ctx=new (window.AudioContext||window.webkitAudioContext)({latencyHint:'interactive',sampleRate:48000});
 if(live.ctx.sampleRate!==48000)throw Error('Neural preview requires a browser AudioContext at 48 kHz');
 if(!live.ctx.audioWorklet)throw Error('This browser does not support AudioWorklet. Try current Safari or Chrome.');
 await live.ctx.audioWorklet.addModule('/live_worklet.js?v=4.6.02-__UI_BUILD__');
 await live.ctx.audioWorklet.addModule('/front_end_worklet.js?v=4.6.02-__UI_BUILD__');
 await live.ctx.audioWorklet.addModule('/output_worklet.js?v=4.6.02-__UI_BUILD__');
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
 live.outputNode=new AudioWorkletNode(live.ctx,'ssb-output-rms',{channelCountMode:'explicit',channelCount:2,numberOfOutputs:2,outputChannelCount:[1,1]});
 live.outputNode.port.onmessage=e=>{if(e.data?.type==='meter'){live.outputMeter=e.data;showLiveMeters(live.neuralNode?.lastMeter || live.node?.lastMeter || {},!!live.neuralNode);}else if(e.data?.type==='vad_audio'){processVadAudio(e.data.audio);}else if(e.data?.type==='qso_audio'){processQsoAudio(e.data);}};
 live.muteGain=live.ctx.createGain();live.muteGain.gain.value=1;live.muted=false;
 live.outputNode.connect(live.matchGain=live.ctx.createGain());live.matchGain.gain.value=1;live.matchLimiter=live.ctx.createDynamicsCompressor();live.matchLimiter.threshold.value=-3;live.matchLimiter.knee.value=0;live.matchLimiter.ratio.value=20;live.matchLimiter.attack.value=0.003;live.matchLimiter.release.value=0.15;
 // The default 2x boost belongs after all matching and before the final
 // safety limiter: suppressors, AGC and the level match keep their settings.
 live.outputBoostGain=live.ctx.createGain();live.outputBoostGain.gain.value=outputBoostBase();live.outputBoostCurrent=outputBoostBase();clearOutputBoostNotice();live.boostCutAt=0;live.boostHot=0;live.outputBoostEngine=null;
 live.matchGain.connect(live.outputBoostGain);live.outputBoostGain.connect(live.matchLimiter);
 live.finalAnalyser=live.ctx.createAnalyser();live.finalAnalyser.fftSize=2048;
 live.matchLimiter.connect(live.finalAnalyser);
 // Mute sits after the monitor tap so the laptop can be silent while remote
 // listeners still receive the processed audio.
 live.finalAnalyser.connect(live.muteGain);live.browserOutputGain=live.ctx.createGain();live.muteGain.connect(live.browserOutputGain);live.browserOutputGain.connect(live.ctx.destination);
 live.frontNode=new AudioWorkletNode(live.ctx,'ssb-front-end',{numberOfOutputs:3,outputChannelCount:[1,1,1]});
 live.frontNode.port.onmessage=e=>{
  if(e.data?.type==='meter')live.frontMeter=e.data;
  else if(e.data?.type==='furnaceSpectrum'&&live.residualNode===live.frontNode)runFurnaceScan(e.data.db,e.data.hz);
 };
 // Restore verified solar notches when a worklet is recreated by changing enhancement engine.
 if(live.preserveSolarRestart && autoNotches.length)setReceiverNotches(autoNotches,combEnabled());
 // The conventional processor is connected only when it is the selected engine.
 live.node.port.onmessage=e=>{let m=e.data;if(m.type==='meter'){
 if($('live-engine').value!=='conventional')return;
 live.node.lastMeter=m;showLiveMeters(m,false);
 live.dspDelayMs=Number.isFinite(m.latency_ms)?m.latency_ms:null;
 $('live-impulses').textContent='Blanked transients: '+(live.frontMeter?.impulses??0)+' · Spectral attenuation: '+(m.nr_attenuation_db||0).toFixed(1)+' dB · Gate attenuation: '+(live.outputMeter?.fixed_output?live.outputMeter.gate_attenuation_db||0:m.gate_attenuation_db||0).toFixed(1)+' dB · VAD-protected bins: '+(m.vad_guided_bins||0);
 }};
 live.analyser=live.ctx.createAnalyser();live.analyser.fftSize=16384;live.analyser.smoothingTimeConstant=.78;
 live.silent=live.ctx.createGain();live.silent.gain.value=0;
 live.analyser.connect(live.silent).connect(live.ctx.destination);
 live.inputCurveAnalyser=live.ctx.createAnalyser();
 live.inputCurveAnalyser.fftSize=16384;live.inputCurveAnalyser.smoothingTimeConstant=.78;
 live.inputCurveAnalyser.connect(live.silent);
 live.notchAnalyser=live.ctx.createAnalyser();live.notchAnalyser.fftSize=8192;live.notchAnalyser.smoothingTimeConstant=.25;live.notchAnalyser.connect(live.silent);
 live.combAnalyser=live.ctx.createAnalyser();live.combAnalyser.fftSize=32768;live.combAnalyser.smoothingTimeConstant=.55;live.combAnalyser.connect(live.silent);
 live.furnaceAnalyser=live.ctx.createAnalyser();live.furnaceAnalyser.fftSize=4096;live.furnaceAnalyser.smoothingTimeConstant=.2;live.furnaceAnalyser.connect(live.silent);
 live.procAnalyser=live.ctx.createAnalyser();
 live.procAnalyser.fftSize=16384;live.procAnalyser.smoothingTimeConstant=.78;
 live.outputNode.connect(live.procAnalyser);
 // Tap the worklet output without playing it twice. This does not buffer audio.
 live.procAnalyser.connect(live.silent);
 live.preGainAnalyser=live.ctx.createAnalyser();live.preGainAnalyser.fftSize=16384;live.preGainAnalyser.smoothingTimeConstant=.78;live.outputNode.connect(live.preGainAnalyser,1,0);live.preGainAnalyser.connect(live.silent);
 live.afInputMeter=createAfMeterTap(live.inputCurveAnalyser);live.afOutputMeter=createAfMeterTap(live.preGainAnalyser);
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
function neuralQuickStatus(message=''){
 const el=$('neural-quick-status');if(!el)return;
 const failure=live.neuralFailure||'';el.textContent=failure||message;el.hidden=!(failure||message);el.classList.toggle('error',!!failure);if(failure)console.warn(failure);
}
function failNeural(ss,node,reason){
 if(ss.stopped||ss.stopping||live.neuralStream!==ss)return;
 saveDpdfFailureTrace(ss,reason);
 ss.stopped=true;ss.worker?.terminate();
 fetch('/api/neural/close',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:ss.id})}).catch(()=>{});
 live.neuralFailure='DPDF stopped: '+reason+' — CF fallback. Select DPDF to retry.';
 try{localStorage.setItem('ssbLastDpdfFailure',JSON.stringify({time:new Date().toISOString(),reason,packet_ms:ss.packetMs,seq:ss.nextSeq||0}));}catch(e){}
 $('neural-perf').textContent=live.neuralFailure;neuralQuickStatus();
 if(live.playing&&live.neuralNode===node){$('live-engine').value='conventional';refreshProcessingPanels();neuralEngineChanged();}
 else liveSay(live.neuralFailure,true);
}
async function startNeuralOrCF(){
 try{await neuralStart();if(live.neuralStream?.stopped)throw Error('neural stream stopped');}
 catch(e){closeNeuralStream();$('live-engine').value='conventional';refreshProcessingPanels();live.neuralFailure='DPDF initialization failed: '+e.message+' — CF fallback.';neuralQuickStatus();sendLiveSettings();}
}
async function neuralStart(){
 const engine=$('live-engine').value;
 if(engine==='conventional')return;
 live.neuralDiagnostics=[];live.neuralFailure='';neuralQuickStatus('DPDF initializing…');
 $('neural-perf').textContent='Initializing '+engine+' (first use may download a model)…';
 if(!live.neuralModuleLoaded){await live.ctx.audioWorklet.addModule('/neural_worklet.js?v=4.6.02-__UI_BUILD__');live.neuralModuleLoaded=true;}
 const packetMs=Number($('neural-block').value);
 const dpdfModel=engine==='dpdfnet'?selectedDpdfModel():null;
  const session=await api('/api/neural/open','POST',{engine,packet_ms:packetMs,model_variant:'pretrained',dpdf_model:dpdfModel});
 const node=new AudioWorkletNode(live.ctx,'ssb-neural-monitor',{
   numberOfOutputs:3,outputChannelCount:[2,1,1],processorOptions:{bufferMs:Number($('neural-buffer').value),packetMs,engine}});
 const ss={id:session.id,engine,modelVariant:'pretrained',packetMs,packetSamples:session.packet_samples,queueDepth:0,stopped:false,times:[],roundtrips:[],misses:0};
 live.neuralNode=node;live.neuralStream=ss;
 node.connect(live.outputNode);
 node.onprocessorerror=()=>{
  failNeural(ss,node,'audio worklet error');
 };
 node.port.onmessage=e=>{
  const msg=e.data;
  if(msg.type==='furnaceSpectrum'&&live.residualNode===node){runFurnaceScan(msg.db,msg.hz);return;}
  if(msg.type==='monitor'){
   if(live.neuralNode!==node||ss.stopped)return;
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
    queue_depth:ss.queueDepth,worker_max_request_ms:ss.maxRequest??'',worker_max_queue:ss.maxQueue??'',main_max_gap_ms:ss.mainMaxGap??'',model_input_peak_dbfs:msg.inputPeakDb,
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
    $('dpdf-guard-status').hidden=!$('dpdf-input-guard').checked;
    $('dpdf-guard-status').textContent='Input peak conditioner: current attenuation '+Number(msg.inputGuardDb).toFixed(1)+' dB · soft-knee samples '+msg.inputGuardSoftSamples;
   if(live.sourceMode==='usb')$('usb-monitor-status').textContent='Live input: '+msg.inputPeakDb+' dBFS peak (approx.)';
   if($('neural-continuity'))$('neural-continuity').textContent=
    'Neural packet delivery: '+msg.latePackets+'/'+msg.receivedPackets+' late · playback missing '+Number(msg.missingSamplePct).toFixed(2)+'% of samples after first second · '+msg.dropoutRuns+' dropout intervals'+
    ' · Transport p95 '+(ss.roundtrips.length?ss.roundtrips.slice().sort((a,b)=>a-b)[Math.ceil(ss.roundtrips.length*.95)-1].toFixed(1):'?')+' ms / '+ss.packetMs+' ms packet duration'+
    ' · buffer '+msg.delayMs+' ms · worker max request '+Number(ss.maxRequest||0).toFixed(1)+' ms · main max gap '+Number(ss.mainMaxGap||0).toFixed(1)+' ms. Missing samples can create audible artifacts.';
   const p95=ss.roundtrips.length?ss.roundtrips.slice().sort((a,b)=>a-b)[Math.ceil(ss.roundtrips.length*.95)-1]:null;
   neuralQuickStatus('DPDF · '+ss.packetMs+' ms blocks · '+msg.delayMs+' ms buffer · '+Number(msg.missingSamplePct||0).toFixed(1)+'% missing · Transport p95 '+(p95==null?'—':p95.toFixed(1)+' ms'));
   if(msg.missing>0)$('neural-perf').textContent='Warning: '+msg.missing+'/'+msg.checked+' neural blocks missing ('+(100*msg.missing/Math.max(1,msg.checked)).toFixed(2)+'%) · inference '+(ss.times.length?ss.times.at(-1).toFixed(1):'?')+' / '+ss.packetMs+' ms · increase A/B buffer if persistent';
  }
 };
 try{await connectDpdfWorker(ss,node);}catch(e){stopNeuralSession(ss,node);throw e;}
 if(ss.stopped||live.neuralStream!==ss){stopNeuralSession(ss,node);throw Error('Neural startup cancelled');}
 sendLiveSettings();
 $('neural-continuity').textContent='Neural packet delivery: waiting for playback data';
 $('neural-perf').textContent='Streaming '+session.model+' · '+packetMs+' ms blocks · buffer '+$('neural-buffer').value+' ms';
 live.neuralDelayMs=Number($('neural-buffer').value);
 $('live-impulses').textContent='Neural processing active';
}
function showLastDpdfFailure(){
 try{const last=JSON.parse(localStorage.getItem('ssbLastDpdfFailure')||'null');liveSay(last?last.time+' · packet '+last.seq+' · '+last.packet_ms+' ms · '+last.reason:'No DPDF streaming failure recorded.',!!last);}catch(e){liveSay('No stored DPDF streaming failure.',false);}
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

let usbManualDevice = false;
function usbManualChoice(){
 usbManualDevice=!!$('usb-monitor-device').value;
 const el=$('usb-monitor-device'),name=el.selectedOptions[0]?.text||'';
 if(usbManualDevice){localStorage.setItem('ssbLastInputDevice',el.value);if(name)localStorage.setItem('ssbLastInputDeviceName',name);}
 else{localStorage.removeItem('ssbLastInputDevice');localStorage.removeItem('ssbLastInputDeviceName');}
 $('usb-auto-label').textContent=name||'system default';
 if($('tabusb').checked&&!live.playing)sourceLabel(inputDeviceLabel(name));
}
async function usbAutomaticChoice(){usbManualDevice=false;$('usb-monitor-device').value='';localStorage.removeItem('ssbLastInputDevice');localStorage.removeItem('ssbLastInputDeviceName');await usbDevices();}
// Input devices come from the Python side; capture never touches the browser.
async function usbDevices(force=false){
 const el=$('usb-monitor-device');
 if(!force && Date.now()-usbDevicesAt<5000 && el.options.length>1)return el.options.length-1;
 const previous=el.value;
 try{
  const r=await api('/api/audio/devices');
  const items=r.devices||[];
  el.innerHTML='';el.add(new Option('System default input',''));
  for(const d of items)el.add(new Option(d.name,String(d.id)));
  const has=id=>items.some(d=>String(d.id)===String(id));
  if(usbManualDevice && has(previous))el.value=previous;
  else {if(usbManualDevice && !has(previous))usbManualDevice=false;
   const preferred=items.find(d=>/\bUSB Audio CODEC\b/i.test(d.name));
   el.value=preferred?String(preferred.id):'';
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
  await audioStopPending.catch(()=>{});
  await rxOutputPromise;
  await api('/api/audio/reset','POST',{});
  const found=await usbDevices(true);
  if(restart)await usbStart();
  if(status&&!restart&&found!==null)status.textContent=found?('Audio inputs rescanned: '+found+(found===1?' device':' devices')):'No audio input devices found.';
 }catch(e){if(status)status.textContent='Audio input rescan failed: '+e.message;}
 finally{if(btn)btn.disabled=false;}
}
async function applyUsbDevice(){
 const sel=$('usb-monitor-device');
 usbManualDevice=!!sel.value;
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
 usbManualChoice();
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
 await audioStopPending.catch(()=>{});
 await rxOutputPromise.catch(()=>{});
 try{await api('/api/digital/stop','POST');}catch(e){}
 const btn=$('usb-monitor-start');if(btn)btn.disabled=true;
 let cap=null;
 try{
  await usbDevices(true);
  const selectedName=$('usb-monitor-device').selectedOptions[0]?.text||'';
  let requested=$('usb-monitor-device').value;
  let requestedName=requested!==''?selectedName:'';
  $('usb-monitor-status').textContent='Starting audio input…';
  try{
   cap=await api('/api/audio/start','POST',{device:requested===''?null:Number(requested),name:requestedName||null});
  }catch(err){
   // A remembered device outlives the hardware: never let that stop capture.
   if(requested===''&&!requestedName)throw err;
   localStorage.removeItem('ssbLastInputDevice');localStorage.removeItem('ssbLastInputDeviceName');
   usbManualDevice=false;requested='';requestedName='';
   $('usb-monitor-status').textContent='Selected input unavailable ('+err.message+'); using the system default…';
   cap=await api('/api/audio/start','POST',{device:null,name:null});
  }
  await usbDevices(true).catch(()=>{});
  await livePrepareAudio();await resumeLiveContext();
  if($('live-engine').value!=='conventional')await startNeuralOrCF();
  await live.ctx.audioWorklet.addModule('/pcm_source_worklet.js?v=__UI_BUILD__');
  live.usbSource=new AudioWorkletNode(live.ctx,'pcm-source',{numberOfInputs:0,outputChannelCount:[1],processorOptions:{contest:listeningMode==='contest'}});
  live.usbSource.port.onmessage=e=>{if(e.data?.type==='state'){live.pcmQueuedSamples=e.data.queuedSamples;live.pcmUnderruns=e.data.underruns;live.pcmDropped=e.data.droppedSamples;}};
  live.capture={device:cap.device,name:cap.name,abort:null,retries:0};
  livePcmStart(live.usbSource);
  await live.ctx.audioWorklet.addModule('/if_demod_worklet.js?v=auto-1-__UI_BUILD__');
  live.ifNode=new AudioWorkletNode(live.ctx,'ssb-if-auto',{outputChannelCount:[1]});
  if(live.ifCarrier)try{live.ifNode.port.postMessage({type:'carrier',hz:live.ifCarrier});}catch(e){}
  live.ifAutoSide=null;
  try{live.ifNode.port.postMessage({type:'sideband',side:effectiveIfSide()});}catch(e){}
  setIfMode(ifModePreference);
  live.ifNode.port.onmessage=e=>{
    const d=e.data;
    if(d.type!=='input-mode' || live.sourceMode!=='usb')return;
    const priorMode=live.ifMode;const changed=priorMode!==d.mode;
    if(['af','if'].includes(d.mode)){live.ifMode=d.mode;updateIfStatus();}
    if(changed && ['if','af'].includes(d.mode) && ['if','af'].includes(priorMode)){
      // An actual AF/IF mode change invalidates audio-frequency notch positions.
      live.solarTracker.reset();live.furnaceTracker?.reset();live.tracks=[];live.generalNotches=[];live.solarNotches=[];live.furnaceNotches=[];autoNotches=[];
      clearSnrMeter();
      setReceiverNotches([],combEnabled());
    }
  };
  // Raw input spectrum for IF carrier estimation (before demodulation).
  live.ifAnalyser=live.ctx.createAnalyser();live.ifAnalyser.fftSize=32768;live.ifAnalyser.smoothingTimeConstant=.5;live.ifCarrier=null;
  live.usbSource.connect(live.ifAnalyser);live.ifAnalyser.connect(live.silent);
  // The decoder is BEFORE both algorithms and BEFORE the analyser. Therefore
  // Original/Processed A/B refers to *demodulated* audio, not raw 12k IF.
  resetBlankerOnNewInput();
  live.usbSource.connect(live.ifNode);
  attachProcessingSource(live.ifNode);
  if(live.neuralNode)live.neuralNode.port.postMessage({type:'activate'});
  live.started=live.ctx.currentTime;live.position=0;live.playing=true;live.sourceMode='usb';live.activeEngine=$('live-engine').value;shareStart();syncFurnaceTimer();syncRxOutput();
  live.timer=setInterval(liveUpdateClock,100);live.scanTimer=setInterval(liveScan,100);live.notchTimer=setInterval(runAutoNotchScan,50);
  if($('usb-monitor-stop'))$('usb-monitor-stop').disabled=false;stream=null;
  sendLiveSettings();
  if(live.preserveSolarRestart && autoNotches.length)setReceiverNotches(autoNotches,combEnabled());
  live.preserveSolarRestart=false;live.restartIfMode=null;
  const label=cap.name||$('usb-monitor-device').selectedOptions[0]?.text||'Default input';currentLiveLabel=inputDeviceLabel(label);sourceLabel(currentLiveLabel);
  $('usb-monitor-status').textContent='Monitoring '+label+' · AF/IF detection active. Use wired headphones.';
  if(appMode==='digital'){if(fldigiMode($('digital-mode').value))digitalStart(true);else digitalFeedStart(true);}
  if(Number.isFinite(live.rigHz))applyRadioSideband(live.rigHz);
  playButtonLabel();
  fadeLiveOutput(1,85);
  if(live.ctx.state==='running')liveSay('Monitoring '+$('live-engine').selectedOptions[0].text+'.');
  else {$('usb-monitor-status').textContent+=' · click the page to allow playback';liveSay('Live input is running; click anywhere on the page to allow audio playback.');}
 }catch(e){
  if(live.capture){livePcmStop();requestAudioStop();live.capture=null;}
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
 const started=performance.now();
 let tail=new Uint8Array(0);
 try{
  const resp=await fetch('/api/audio/stream',{signal:ac.signal,cache:'no-store'});
  if(!resp.ok||!resp.body)throw Error('HTTP '+resp.status);
  const reader=resp.body.getReader();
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
 }catch(e){if(!ac.signal.aborted)console.warn('USB audio stream interrupted',e);}
 const capture=live.capture;
 if(ac.signal.aborted||capture?.abort!==ac)return;
 if(performance.now()-started>15000)capture.retries=0;
 while(capture.retries<3){
  capture.retries++;
  liveSay('USB audio stopped. Reconnecting to '+capture.name+'…',true);
  await new Promise(resolve=>setTimeout(resolve,750));
  if(ac.signal.aborted||live.capture!==capture)return;
  try{
   const reopening=api('/api/audio/start','POST',{name:capture.name,strict_name:true});
   audioStopPending=reopening;
   const state=await reopening;
   if(ac.signal.aborted||live.capture!==capture)return;
   if(!state.stream_open)throw Error('Input did not reopen');
   liveSay('');
   void livePcmStart(node);
   return;
  }catch(e){if(!ac.signal.aborted)console.warn('USB audio reconnect failed',e);}
 }
 if(!ac.signal.aborted&&live.capture===capture)liveSay('USB audio could not reconnect. Check the input connection and restart listening.',true);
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
 const engineDsp=live.activeEngine==='conventional'?live.dspDelayMs:live.neuralDelayMs;
 const dsp=Number.isFinite(engineDsp)?engineDsp+(live.qsoActive?1300:0):engineDsp;
 if(dsp==null||!Number.isFinite(dsp))return null;
 const c=live.ctx;
 const output=1000*((Number(c.baseLatency)||0)+(Number(c.outputLatency)||0)); // Native routed output adds transport/device delay not measured here.
 // Capture runs in the app process now; the page cannot see its latency.
 const rawCapture=NaN;
 const captureKnown=false;
 const capture=0;
 const pcmQueue=live.sourceMode==='usb'?Math.max(0,live.pcmQueuedSamples??((listeningMode==='contest'?2:4)*1024))/48:0;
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
   (b.pcmQueue?' + PCM buffer '+Math.round(b.pcmQueue)+' ms (underruns '+(live.pcmUnderruns||0)+', discarded '+Math.round((live.pcmDropped||0)/48)+' ms)':'')+' + browser output '+Math.round(b.output)+' ms'+
   (b.live?(b.captureKnown?' + capture '+Math.round(b.capture)+' ms':' + capture latency not reported by the browser'):'')+
   '. Neural playback delay includes model and HTTP arrival; OS/DAC/headphone delay'+(rxOutputConfig?.monitor?' and buffered native output transport':'')+' is not included.';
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
  if($('live-engine').value!=='conventional')await startNeuralOrCF();
  if(live.position>=live.buffer.duration-.04)live.position=0;
  resetBlankerOnNewInput();
  live.source=live.ctx.createBufferSource();live.source.buffer=live.buffer;
  attachProcessingSource(live.source);
  live.started=live.ctx.currentTime;live.playing=true;live.sourceMode='file';live.activeEngine=$('live-engine').value;live.requestedStop=false;shareStart();syncFurnaceTimer();syncRxOutput();
  let source=live.source;
  source.onended=()=>{if(live.source!==source)return;
   const manual=live.requestedStop;
   if(!manual){const wait=(live.neuralNode?Number($('neural-buffer').value)+150:0)+(live.qsoActive?1400:0);setTimeout(()=>{if(live.source===source){live.position=live.buffer.duration;liveStop();liveUpdateClock();$('live-play').textContent='▶ Play';}},wait);}
  };
  sendLiveSettings();
  if(live.preserveSolarRestart && autoNotches.length)setReceiverNotches(autoNotches,combEnabled());
  live.preserveSolarRestart=false;live.restartIfMode=null;
  if(live.neuralNode)live.neuralNode.port.postMessage({type:'activate'});
  live.source.start(0,live.position);
  if(appMode==='digital'){if(fldigiMode($('digital-mode').value))digitalStart(true);else digitalFeedStart(true);}
  live.timer=setInterval(liveUpdateClock,100);
  live.scanTimer=setInterval(liveScan,100);live.notchTimer=setInterval(runAutoNotchScan,50);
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
