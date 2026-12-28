function setLevelBar(id,db){
 const bar=$(id);if(!bar)return;
 if(!Number.isFinite(db)){bar.style.width='0%';bar.dataset.level='idle';return;}
 const pct=Math.max(0,Math.min(100,(Number(db)+60)/60*100));
 bar.style.width=pct.toFixed(1)+'%';
 bar.dataset.level=db>=-3?'clip':(db>=-18?'hot':(db>=-45?'normal':'weak'));
}
function outputBoostBase(){
 if(fixedSsbOutput())return 1;
 // DPDFNet output is quieter than the shared receiver reference on weak
 // signals. Give the neural path a little more fixed makeup, before the same
 // safety limiter; the distortion guard still reduces it if it is squashed.
 return suppressionOn()&&$('live-engine')?.value!=='conventional'?2.0:1.5;
}
function clearOutputBoostNotice(){
 live.outputBoostNotice='';
 if(live.outputBoostNoticeTimer){clearTimeout(live.outputBoostNoticeTimer);live.outputBoostNoticeTimer=null;}
}
function setOutputBoostNotice(text){
 live.outputBoostNotice=text;
 if(live.outputBoostNoticeTimer)clearTimeout(live.outputBoostNoticeTimer);
 live.outputBoostNoticeTimer=setTimeout(clearOutputBoostNotice,5000);
}
function checkOutputBoost(){
 if(!live.outputBoostGain||!live.matchLimiter||!live.ctx)return;
 if(fixedSsbOutput()){if(live.outputBoostCurrent!==1)syncFixedOutputGraph();return;}
 const base=outputBoostBase();
 if(live.outputBoostEngine!==live.activeEngine){
  live.outputBoostEngine=live.activeEngine;
  live.outputBoostCurrent=base;clearOutputBoostNotice();live.boostCutAt=0;live.boostHot=0;
  live.outputBoostGain.gain.setTargetAtTime(base,live.ctx.currentTime,0.04);
 }
 let peak=0;
 if(live.finalAnalyser){
  const b=new Float32Array(live.finalAnalyser.fftSize);
  live.finalAnalyser.getFloatTimeDomainData(b);
  for(let i=0;i<b.length;i++){const v=Math.abs(b[i]);if(v>peak)peak=v;}
 }
 // The compressor's reduction is the earliest reliable sign that the boost
 // is being squashed; the final peak catches a guard overshoot as a fallback.
 // The neural path runs a higher makeup gain, so accept more sustained limiting
 // there before backing off; a single transient never cuts the boost.
 const neural=suppressionOn()&&$('live-engine')?.value!=='conventional';
 // Let the safety limiter work: only sustained, heavy gain reduction should
 // cost output boost. Normal speech peaks and brief limiter action are fine.
 const peakLimit=1.0;
 const reductionLimit=neural?-10.0:-8.0;
 const sustained=neural?6:4;
 const reduction=Number(live.matchLimiter.reduction)||0;
 if(!(peak>peakLimit || reduction<reductionLimit)){live.boostHot=0;return;}
 live.boostHot=(live.boostHot||0)+1;
 if(live.boostHot<sustained)return;
 const now=performance.now();
 if(now-(live.boostCutAt||0)<450)return;
 const next=Math.max(1,Math.round((live.outputBoostCurrent-0.1)*10)/10);
 if(next>=live.outputBoostCurrent)return;
 live.boostCutAt=now;live.outputBoostCurrent=next;
 live.outputBoostGain.gain.setTargetAtTime(next,live.ctx.currentTime,0.04);
 setOutputBoostNotice(next<=1.001
  ?'Distortion detected — output boost disabled automatically.'
  :'Distortion detected — output boost reduced automatically to '+next.toFixed(1)+'×.');
}
function syncFixedOutputGraph(){
 if(!live.ctx)return;
 if(fixedSsbOutput()){
  if(live.matchGain)live.matchGain.gain.setTargetAtTime(1,live.ctx.currentTime,.015);
  if(live.outputBoostGain)live.outputBoostGain.gain.setTargetAtTime(1,live.ctx.currentTime,.015);
  live.outputBoostCurrent=1;live.outputBoostEngine=null;live.boostHot=0;clearOutputBoostNotice();
 }else if(live.outputBoostEngine===null){live.outputBoostCurrent=outputBoostBase();if(live.outputBoostGain)live.outputBoostGain.gain.setTargetAtTime(live.outputBoostCurrent,live.ctx.currentTime,.04);live.outputBoostEngine=live.activeEngine;}
}
function showLiveMeters(m,neural=false){
 const display=v=>Number.isFinite(v)?Number(v).toFixed(1)+' dBFS':'—';
 const inputDb=neural?m.rms_demod_db:(live.frontMeter?.rms_demod_db??m.rms_demod_db);
 const speakerDb=Number.isFinite(live.passbandSpeakerDb)?live.passbandSpeakerDb:live.outputMeter?.rms_speaker_db;
 if(!fixedSsbOutput()&&live.matchGain&&Number.isFinite(inputDb)&&Number.isFinite(speakerDb)){
  // Never boost the output to match the input during a noise-only interval;
  // that would undo the suppressor and the new pause gate.  The checkbox is
  // authoritative, and comb filters are excluded on purpose: restoring the
  // input RMS would put back exactly the interference the notches removed,
  // making Furnace/Solar comb inaudible.
  const speech=!!live.outputMeter?.speech_active;
  const supp=Number(live.outputMeter?.suppression_db)||0;
  const matchOn=$('level_match')?.checked && !combEnabled();
  // Taper restoration out as suppression rises instead of switching off at a
  // hard boundary; that boundary made the gain jump when a strong suppressor
  // crossed it (audible pumping). The neural model loses level as well as
  // noise, so allow more restoration before the taper reaches zero.
  const taperDb=neural?24:12;
  const taper=neural?Math.max(.6,Math.min(1,1-supp/taperDb)):Math.max(0,Math.min(1,1-supp/taperDb));
  const wanted=Math.max(0.5,Math.min(8,Math.pow(10,(inputDb-speakerDb)/20)));
  const target=matchOn&&speech?1+(wanted-1)*taper:1;
  live.matchGain.gain.value+=(target-live.matchGain.gain.value)*0.03;
 }
 // Comparable AF levels come from the independent, pre-gain meter taps.
 const speech=live.outputMeter?.rms_mode==='classic'?'classic matching':(live.outputMeter?.speech_active?'probable speech':'no confident speech / gain held');
 const vadMeter=live.outputMeter?.vad_enabled && live.outputMeter.vad_fraction!=null && live.outputMeter.vad_age_ms<500?' · VAD speech state '+Math.round(live.outputMeter.vad_fraction*100)+'%':'';
 const gainGuard=live.outputMeter?.vad_gain_inhibit?' · VAD: noise-gain hold':'';
 const align=neural?' · dry-path alignment '+(m.alignment_ms??0)+' ms ('+(m.alignment_source||'measured')+(m.alignment_corr==null?'':', correlation '+m.alignment_corr)+')':'';
 const activity=$('rms-activity');
 if(fixedSsbOutput()){
  const o=live.outputMeter||{};activity.classList.remove('distortion-warning');
  activity.textContent='Volume '+$('rx-volume-out').textContent+' · gate '+Number(o.gate_attenuation_db||0).toFixed(1)+' dB · peak guard '+Number(o.peak_guard_db||0).toFixed(1)+' dB'+align;
 }else if(live.outputBoostNotice){
  activity.textContent=live.outputBoostNotice;
  activity.classList.add('distortion-warning');
 }else{
  const lufsDb=live.outputMeter?.lufs_db,lufsFast=live.outputMeter?.lufs_fast_db;
  const lufsText=(Number.isFinite(lufsDb)||Number.isFinite(lufsFast))
   ?'LUFS '+(Number.isFinite(lufsFast)?Number(lufsFast).toFixed(1):'—')+' now · '+
    (Number.isFinite(lufsDb)?Number(lufsDb).toFixed(1):'—')+' 3 s → '+
    Number(live.outputMeter?.lufs_target_db??-14).toFixed(0)+' · loudness gain '+
    Number(live.outputMeter?.lufs_gain_db??0).toFixed(1)+' dB'
   :'LUFS measuring';
  activity.textContent='RMS: '+speech+' · gain '+Number(live.outputMeter?.rms_gain_db??0).toFixed(1)+' dB · target '+Number(live.outputMeter?.matching_target_db??0).toFixed(1)+' dB · peak guard '+Number(live.outputMeter?.peak_guard_db??0).toFixed(1)+' dB · pause '+Number(live.outputMeter?.pause_attenuation_db??0).toFixed(1)+' dB · '+lufsText+vadMeter+gainGuard+align+' · output boost '+live.outputBoostCurrent.toFixed(1)+'×';
  if(live.outputMeter?.qso_active){const q=live.outputMeter;activity.textContent='QSO · '+(q.qso_failed?'analysis failed / unity gain':'gain '+Number(q.qso_gain_db??0).toFixed(1)+' dB · pause '+Number(q.qso_pause_db??0).toFixed(1)+' dB')+' · missed evidence '+(q.qso_missing_frames??0)+' · late/rejected '+(q.qso_rejected_frames??0)+' · +'+q.qso_delay_ms+' ms · output boost '+live.outputBoostCurrent.toFixed(1)+'×';}
  activity.classList.remove('distortion-warning');
 }
}
function refreshProcessingPanels(){
 const engine=$('live-engine').value;
 const isNeural=engine!=='conventional';
 const on=suppressionOn();
 $('conventional-quick').classList.toggle('hidden',!on||isNeural);
 $('neural-quick').classList.toggle('hidden',!on);
 $('shared-gate-row').classList.toggle('hidden',!on||(!fixedSsbOutput()&&isNeural));
 $('rx-volume-control').style.display=fixedSsbOutput()?'inline-flex':'none';
 $('ssb-vad-controls').hidden=!fixedSsbOutput();$('legacy-output-settings').hidden=fixedSsbOutput();$('fixed-output-note').hidden=!fixedSsbOutput();syncGateEngine();
 $('neural-control').classList.toggle('inactive-engine',!on||!isNeural);
 $('conventional-control').classList.toggle('inactive-engine',!on||isNeural);
 $('conventional-control').hidden=isNeural;
 $('neural-control').hidden=!isNeural;

 syncEngineButtons();

}
async function processingEngineChanged(){
 if(listeningMode==='contest'&&$('live-engine').value==='dpdfnet'){$('neural-block').value='40';$('neural-buffer').value='80';}
 refreshProcessingPanels();
 await neuralEngineChanged();
}
function chooseNeuralSetting(id,value){
 const selector=$(id);
 if(selector.value===value)return;
 selector.value=value;
 syncNeuralButtons();
 if(id==='neural-artifact')neuralSettings();
 else neuralEngineChanged();
}
function syncNeuralButtons(){
 for(const button of document.querySelectorAll('.neural-option-buttons [data-setting]')){
  const active=$(button.dataset.setting).value===button.dataset.value;
  button.classList.toggle('active',active);
  button.setAttribute('aria-pressed',String(active));
 }
}
function neuralWetChanged(){
 updateEnhancementMixReadout();
 if(remotePage()){sendLiveSettings();return;}
 neuralSettings();
}
function updateEnhancementMixReadout(){
 const wet=Number($('neural-wet').value);
 $('neural-wet-readout').textContent=wet+'%';
}
function changeNeuralBuffer(){const ms=Number($('neural-buffer').value);if(live.neuralNode&&Number.isFinite(ms)){live.neuralNode.port.postMessage({type:'buffer',ms});live.neuralDelayMs=ms;}}
function neuralSettings(){
 updateEnhancementMixReadout();
 const wet=Number($('neural-wet').value)/100;
 if(live.node)live.node.port.postMessage({type:'mix',wet});
 $('dpdf-guard-status').hidden=true;
 if(live.neuralNode)live.neuralNode.port.postMessage({type:'settings',bypass:!suppressionOn(),wet,adaptiveWet:false,artifactMode:$('neural-artifact').value,dpdfInputGuard:$('dpdf-input-guard').checked});
}
// Switching changes only the processing branch. Keep the source, IF decoder,
// input analysers and USB media tracks connected throughout the transition.
// In particular, never leave the persistent output AudioWorklet faded to zero.
let engineSwitching=false,engineSwitchPending=false,bypassRevision=0;
function fadeLiveOutput(target,ms=85){
 if(live.outputNode)live.outputNode.port.postMessage({type:'fade',target,ms});
}
function unlinkProcessingBranch(input,node){
 if(!input)return;
 if(node){try{input.disconnect(node);}catch(e){} }
 else{
  try{input.disconnect(live.frontNode);}catch(e){}
  try{live.frontNode?.disconnect(live.node);}catch(e){}
  try{live.node?.disconnect(live.outputNode);}catch(e){}
 }
}
// Reference for the existing AF level/SNR meters; never used for the blue spectrum.
function bindInputCurve(node,neural=false){
 if(!live.inputCurveAnalyser||!node)return;
 if(live.inputCurveSource)try{live.inputCurveSource.disconnect(live.inputCurveTarget);}catch(e){}
 if(live.inputCurveSplitter)try{live.inputCurveSplitter.disconnect();}catch(e){}
 live.inputCurveSource=node;live.inputCurveSplitter=null;
 if(neural){
  const splitter=live.ctx.createChannelSplitter(2);
  node.connect(splitter);splitter.connect(live.inputCurveAnalyser,1);
  live.inputCurveSplitter=splitter;live.inputCurveTarget=splitter;
 }else{
  node.connect(live.inputCurveAnalyser);live.inputCurveTarget=live.inputCurveAnalyser;
 }
}
function bindResidualAnalysers(node){
 if(live.residualNode){
  try{live.residualNode.disconnect(live.combAnalyser,1);}catch(e){}
  try{live.residualNode.disconnect(live.notchAnalyser,2);}catch(e){}
 }
 live.residualNode=node;
 if(node){
  node.connect(live.combAnalyser,1,0);
  node.connect(live.notchAnalyser,2,0);
 }
}
function linkConventionalBranch(input){
 if(!input||!live.frontNode||!live.node||!live.outputNode)throw Error('Conventional audio graph unavailable');
 input.connect(live.frontNode);live.frontNode.connect(live.node);live.node.connect(live.outputNode);
 bindInputCurve(live.frontNode);bindResidualAnalysers(live.frontNode);
}
// Live capture and file playback must enter the receiver through exactly the
// same graph.  Keeping this here means the furnace/solar analysers always tap
// the same pre-front-end signal and the selected engine always feeds
// outputNode, whichever source is playing; a test on a file is then a valid
// test of the live chain.
function attachProcessingSource(source){
 if(!source)throw Error('No audio source to process');
 if(live.neuralNode){source.connect(live.neuralNode);bindInputCurve(live.neuralNode,true);bindResidualAnalysers(live.neuralNode);}
 else linkConventionalBranch(source);
 source.connect(live.analyser);source.connect(live.furnaceAnalyser);
}
async function switchLiveEnhancement(){
 ++bypassRevision; // cancel pending bypass A/B transition
 const input=live.sourceMode==='usb'?live.ifNode:live.source;
 if(!input||!live.outputNode)return;
 const target=$('live-engine').value;
 const oldNode=live.neuralNode,oldStream=live.neuralStream;
 let newNode=null;
 try{
  // Load the new model while the existing branch continues playing.
  if(target!=='conventional'){
   await neuralStart();
   newNode=live.neuralNode;
  }
  fadeLiveOutput(0,55);
  await new Promise(resolve=>setTimeout(resolve,70));
  unlinkProcessingBranch(input,oldNode);
  if(oldNode)stopNeuralSession(oldStream,oldNode);
  if(target==='conventional'){
   live.neuralNode=null;live.neuralStream=null;
   linkConventionalBranch(input);
  }else{
   if(!newNode)throw Error('Neural audio graph unavailable');
   input.connect(newNode);bindInputCurve(newNode,true);bindResidualAnalysers(newNode);newNode.port.postMessage({type:'activate'});
  }
  live.activeEngine=target;if(target==='conventional')neuralQuickStatus();
  if(live.qsoActive){stopVad();live.vadError=false;}
  live.outputNode.port.postMessage({type:'reset_matching'});
  sendLiveSettings();
  liveSay('Monitoring '+$('live-engine').selectedOptions[0].text+' without reopening the audio input.');
 }catch(e){
  // Recover sound rather than stranding the user with a silent USB receiver.
  const candidate=live.neuralNode;
  if(candidate){unlinkProcessingBranch(input,candidate);stopNeuralSession(live.neuralStream,candidate);}
  if(oldNode && oldNode!==candidate){unlinkProcessingBranch(input,oldNode);stopNeuralSession(oldStream,oldNode);}
  live.neuralNode=null;live.neuralStream=null;
  // A backend initialization failure can occur before the old conventional
  // branch was disconnected. Unlink it first to avoid a doubled signal.
  unlinkProcessingBranch(input,null);
  try{linkConventionalBranch(input);}catch(recoveryError){liveSay('Audio recovery failed: '+recoveryError.message,true);}
  live.activeEngine='conventional';if(live.qsoActive){stopVad();live.vadError=false;}live.outputNode?.port.postMessage({type:'reset_matching'});$('live-engine').value='conventional';refreshProcessingPanels();
  live.neuralFailure='DPDF failed: '+e.message+' — CF restored.';neuralQuickStatus();
  liveSay(live.neuralFailure,true);
 }finally{
  fadeLiveOutput(1,85);
 }
}
async function neuralEngineChanged(){
 if($('live-engine').value==='conventional'){
  if(live.neuralStream)live.neuralStream.stopping=true;
  live.neuralFailure='';
  neuralQuickStatus();
  if($('live-status').textContent.startsWith('DPDF'))liveSay('');
 }
 syncNeuralButtons();
 if(!live.playing){return;}
 if(engineSwitching){engineSwitchPending=true;return;}
 engineSwitching=true;
 try{do{engineSwitchPending=false;await switchLiveEnhancement();}while(engineSwitchPending&&live.playing);}
 finally{engineSwitching=false;fadeLiveOutput(1,85);}
}
