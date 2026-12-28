// Live Preview uses browser AudioWorklet DSP: settings are changed in-place.
// State-preserving neural backend streams run alongside conventional live DSP.
const live = {
  ctx:null, buffer:null, loaded:false,fileDuration:0,pendingSeekRatio:null,dspDelayMs:null,neuralDelayMs:null,delaySmoothedMs:null,delayTick:null,inputTrack:null,node:null, frontNode:null, frontMeter:null, source:null, analyser:null,combAnalyser:null,furnaceAnalyser:null,procAnalyser:null,
  silent:null, playing:false, position:0, started:0, requestedStop:false,
  timer:null, scanTimer:null, tracks:[], solarTracker:new SolarCombTracker(),furnaceTracker:new FurnaceCombTracker(),solarLog:[],solarLastLog:-1,preserveSolarRestart:false,restartIfMode:null,tick:0, info:'', sourceId:0,
  outputNode:null,outputMeter:null,outputBoostGain:null,finalAnalyser:null,outputBoostCurrent:1.5,outputBoostNotice:'',outputBoostNoticeTimer:null,boostCutAt:0,vadSession:null,vadStarting:false,vadGeneration:0,vadError:false,neuralNode:null, neuralStream:null, neuralDiagnostics:[], neuralModuleLoaded:false, fileRec:null, furnaceTimer:null, furnaceNotches:[], solarNotches:[], furnaceStatus:'Furnace comb off', solarStatus:'Solar off', furnaceUiTick:0, usbSource:null, usbStream:null, pcmQueued:null, ifNode:null, ifMode:null, sourceMode:null,
  // Band slider, remote bridge and remote-microphone state.
  rigBand:null,rigBandView:null,rigBandName:'',rigHz:null,rigDragging:false,
  delayDisplay:null,wfPrev:null,wfDrawn:null,
  remoteMic:{stream:null,ctx:null,source:null,node:null,gain:null,on:false,keyed:false,busySend:false,levelDb:-120,deviceId:'',labelled:false,vox:false,voxTimer:null,voxHoldUntil:0},
};
window.__ssbLiveReady=true;
function liveSay(m,error=false){const el=$('live-status');if(!el)return;el.textContent=m;el.classList.toggle('error',error);el.hidden=!error;}
function fmtTime(t){const n=Math.max(0,Math.floor(t));return String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0');}
// Contest path is a processing-route selection, NOT a clickless noise-reduction preset.
// The fastest mode uses the already shared receiver front end; it does not enable
// adaptive v3, because it adds 12 ms of lookahead.
let listeningMode='casual',savedCasualEngine='conventional',savedCasualBuffer='240',savedCasualPacket='40',listeningModeBusy=false;
function updateListeningModeButtons(){
 for(const mode of ['contest','casual']){
  const b=$('mode-'+mode);if(!b)continue;
  const active=mode===listeningMode;b.classList.toggle('active',active);b.setAttribute('aria-pressed',String(active));
 }
 const d=$('mode-description');if(d)d.textContent=listeningMode==='contest'
  ?'Lowest latency: zero-latency blanker; DPDF 60 ms buffer.'
  :'Full enhancement: conventional or DPDFNet-2 / DPDFNet-8.';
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
    $('neural-buffer').value='80';$('neural-block').value='40';
   }else{
    $('live-engine').value='conventional';
   }
   updateListeningModeButtons();refreshProcessingPanels();
   if(live.playing){
    // A buffer change alone must not rebuild the model: restarting it leaves
    // a half-second hole in the received audio. Only a packet-size change
    // requires a new backend session.
    if(live.activeEngine!==$('live-engine').value || (neural && savedCasualPacket!=='40')){
     await neuralEngineChanged();
    }else{
     fadeLiveOutput(0,35);
     await new Promise(resolve=>setTimeout(resolve,47));
     if(neural && live.neuralNode)live.neuralNode.port.postMessage({type:'buffer',ms:80});
     live.neuralDelayMs=neural?80:live.neuralDelayMs;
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
 }finally{live.usbSource?.port.postMessage({type:'buffer-profile',contest:listeningMode==='contest'});listeningModeBusy=false;updateListeningModeButtons();}
}
function liveParams(){return {
 enhancement_wet:Number($('neural-wet').value)/100,
 enable_blanker:$('enable_blanker').checked,
 enable_notch:$('enable_notch').checked,
 enable_nr:$('enable_nr').checked,
 enable_bandpass:$('enable_bandpass').checked,band_low:Number($('band_low').value),band_high:Number($('band_high').value),band_order:Number($('band_order').value),notch_manual:$('notch_manual').checked,notch_frequency:Number($('notch_frequency').value),
 blank_threshold:Number($('blank_threshold').value),
 blank_max_ms:Number($('blank_max_ms').value),blanker_mode:listeningMode==='contest'?'classic':$('blanker-mode').value,
 notch:Number($('notch').value),
 notch_width:Number($('notch_width').value),
 notch_threshold:Number($('notch_threshold').value),
 nr:Number($('nr').value),suppression_level:suppressionLevel,mvdr_candidate:!!$('mvdr_candidate')?.checked,mvdr_level:Number($('cf-spectral-level')?.value)||3, nr_method:'spectral',chain_order:chainOrder(),chain_enabled:chainEnabled(),chain_strength:chainStrength(),adaptive_wide_noise:$('adaptive_wide_noise').checked,enable_gate:$('enable_gate').checked,gate_threshold:Number($('gate_threshold').value),gate_depth:Number($('gate_depth').value),gate_hold:Number($('gate_hold').value),gate_release:Number($('gate_release').value),gain:fixedSsbOutput()?Number($('gain').value):digitalOutputGain,level_match:$('level_match').checked,conventional_rms_mode:$('output-rms-mode').value,
// Shared output stage: a remote page must be able to set these too.
lufs_target:$('lufs_target').checked,audible_target_enabled:$('audible-target-enable').checked,
audible_target_db:Number($('audible-target-db').value),vad_mode:$('vad-mode').value,gate_vad_mode:$('gate-vad-mode').value,gate_vad_threshold:Number($('gate-vad-threshold').value),gate_vad_hold:Number($('gate-vad-hold').value)
};}
function processingHighHz(){return Number($('band_high').value);}
function frontEndParams(){return {...liveParams(),furnace_detector:!!$('furnace_comb').checked,enable_notch:$('enable_notch').checked||combEnabled()||$('adjacent_enable').checked};}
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

 if(live.node){const params=liveParams();params.enable_bandpass=false;params.enable_blanker=false;params.enable_notch=false;if(fixedSsbOutput())params.enable_gate=false;const wantNr=$('enable_nr').checked&&(Object.values(chainEnabled()).some(Boolean)||(!fixedSsbOutput()&&$('enable_gate').checked));params.low_latency=listeningMode==='contest';params.fast_path=listeningMode==='contest'&&!wantNr;live.node.port.postMessage({type:'parameters',params,bypass:!suppressionOn()});

 }
 applyCombNotches();
 postOutputSettings();neuralSettings();drawSpectrum();}
function postOutputSettings(){
 // A remote page has no output worklet: the host owns this stage, so the
 // setting has to travel as a command instead of being posted locally.
 if(remotePage()){sendLiveSettings();return;}
 syncFixedOutputGraph();
 if(live.outputNode)live.outputNode.port.postMessage({type:'settings',fixedOutput:fixedSsbOutput(),gateEnabled:fixedSsbOutput()&&suppressionOn()&&$('enable_gate').checked&&($('live-engine').value==='dpdfnet'||$('enable_nr').checked),gateThreshold:Number($('gate_threshold').value),gateDepth:Number($('gate_depth').value),gateHold:Number($('gate_hold').value),gateRelease:Number($('gate_release').value),match:!fixedSsbOutput()&&$('level_match').checked,mode:$('output-rms-mode').value,gain:fixedSsbOutput()?Number($('gain').value):digitalOutputGain,bypass:!suppressionOn(),lufsTarget:!fixedSsbOutput()&&$('lufs_target').checked,audibleTargetEnabled:$('audible-target-enable').checked,audibleTargetDb:Number($('audible-target-db').value),restoreTaperDb:$('live-engine').value==='conventional'?12:24,restoreFloor:$('live-engine').value==='conventional'?0:.6,finalBandLimit:$('enable_bandpass').checked,finalBandHigh:Number($('band_high').value),finalBandLow:Number($('band_low').value),finalBandOrder:Number($('band_order').value)});
 const mode=selectedVadMode();
 if(fixedSsbOutput()){
  if(mode==='v12_gate'&&live.outputNode&&gateVadEligible()){if(live.vadSession&&live.vadSession.mode!==mode)stopVad();startVad();}
  else{stopVad();$('gate-vad-status').textContent=$('gate-vad-mode').value==='off'?'Off':'Available only with CF, Casual, and time gate enabled';}return;
 }
 if(listeningMode!=='contest' && mode!=='off' && !(mode==='qso'&&appMode==='digital'))startVad();else stopVad();
}
function gateVadEligible(){return fixedSsbOutput()&&listeningMode==='casual'&&suppressionOn()&&$('live-engine').value==='conventional'&&$('enable_gate').checked&&$('enable_nr').checked;}
function selectedVadMode(){return fixedSsbOutput()?$('gate-vad-mode').value:$('vad-mode').value;}
function gateVadChanged(){stopVad();live.vadError=false;sendLiveSettings();}
function vadStatus(message){$(fixedSsbOutput()?'gate-vad-status':'vad-status').textContent='VAD: '+message;}
