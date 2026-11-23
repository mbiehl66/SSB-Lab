function refreshProcessingPanels(){
 const engine=$('live-engine').value;
 const isNeural=engine!=='conventional';
 const on=suppressionOn();
 $('conventional-quick').classList.toggle('hidden',!on||isNeural);
 $('neural-quick').classList.toggle('hidden',!on||!isNeural);
 $('neural-control').classList.toggle('inactive-engine',!on||!isNeural);
 $('conventional-control').classList.toggle('inactive-engine',!on||isNeural);

 syncEngineButtons();

}
async function processingEngineChanged(){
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
let neuralWetManual=false;
function neuralWetChanged(){neuralWetManual=true;neuralSettings();}
function neuralSettings(){
 $('neural-wet-readout').textContent=$('neural-wet').value+'% neural';
 $('dpdf-guard-status').textContent='Input peak conditioner: '+($('dpdf-input-guard').checked?'enabled for DPDFNet only':'off');
 if(live.neuralNode)live.neuralNode.port.postMessage({type:'settings',bypass:!suppressionOn(),wet:Number($('neural-wet').value)/100,adaptiveWet:false,artifactMode:$('neural-artifact').value,dpdfInputGuard:$('dpdf-input-guard').checked});
}
// Switching changes only the processing branch. Keep the source, IF decoder,
// input analysers and USB media tracks connected throughout the transition.
// In particular, never leave the persistent output AudioWorklet faded to zero.
let engineSwitching=false,engineSwitchPending=false,bypassRevision=0;
function fadeLiveOutput(target,ms=85){
 if(live.outputNode)live.outputNode.port.postMessage({type:'fade',target,ms});
}
function ensureFrontInput(input){
 if(!input||!live.frontNode)return;
 if(live.frontInputNode===input)return;
 if(live.frontInputNode)try{live.frontInputNode.disconnect(live.frontNode);}catch(e){}
 input.connect(live.frontNode);
 live.frontInputNode=input;
}
function unlinkProcessingBranch(input,node){
 if(!input)return;
 if(node){try{input.disconnect(node);}catch(e){}}
 else{
  try{input.disconnect(live.frontNode);}catch(e){}
  if(live.frontInputNode===input)live.frontInputNode=null;
  try{live.frontNode?.disconnect(live.node);}catch(e){}
  try{live.node?.disconnect(live.outputNode);}catch(e){}
 }
}
function linkConventionalBranch(input){
 if(!input||!live.frontNode||!live.node||!live.outputNode)throw Error('Conventional audio graph unavailable');
 ensureFrontInput(input);
 live.frontNode.connect(live.node);live.node.connect(live.outputNode);
}
// Live capture and file playback must enter the receiver through exactly the
// same graph.  Keeping this here means the furnace/solar analysers always tap
// the same pre-front-end signal and the selected engine always feeds
// outputNode, whichever source is playing; a test on a file is then a valid
// test of the live chain.
function attachProcessingSource(source){
 if(!source)throw Error('No audio source to process');
 if(live.neuralNode){
  // Always feed the independent front-end: its filtered/blanked/notched
  // output remains audible when neural suppression is bypassed in Digital.
  ensureFrontInput(source);
  source.connect(live.neuralNode);
 }else linkConventionalBranch(source);
 source.connect(live.analyser);source.connect(live.combAnalyser);source.connect(live.furnaceAnalyser);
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
   ensureFrontInput(input);
   input.connect(newNode);newNode.port.postMessage({type:'activate'});
  }
  live.activeEngine=target;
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
  live.activeEngine='conventional';live.outputNode?.port.postMessage({type:'reset_matching'});$('live-engine').value='conventional';refreshProcessingPanels();
  liveSay('Neural engine failed; conventional audio restored. '+e.message,true);
 }finally{
  // Move Digital monitoring to the newly selected conventional/neural branch.
  // Do not reconnect the speech RMS/limiter path to the CW speaker output.
  if(typeof syncDigitalMonitorAudio==='function')syncDigitalMonitorAudio();
  fadeLiveOutput(1,85);
 }
}
async function neuralEngineChanged(){
 syncNeuralButtons();
 if(!live.playing){return;}
 if(engineSwitching){engineSwitchPending=true;return;}
 engineSwitching=true;
 try{do{engineSwitchPending=false;await switchLiveEnhancement();}while(engineSwitchPending&&live.playing);}
 finally{engineSwitching=false;fadeLiveOutput(1,85);}
}
async function poll(){try{
 const s=await api('/api/status'),r=s.recording;active=r.active;busy=s.busy;
 $('startrec').disabled=active||busy;$('stoprec').disabled=!active;
 $('health').textContent=active?'● Recording':busy?'● Working':'● Ready';
 $('meterfill').style.width=Math.min(100,100*r.peak)+'%';
 $('peak').textContent='Input peak: '+(20*Math.log10(Math.max(r.peak,0.000001))).toFixed(1)+' dBFS'+(r.clipping?'  CLIPPING':'');
 $('duration').textContent=fmtTime(r.elapsed);
 if(s.error)msg(s.error,true);else if(busy)msg(s.status);
 if(s.selected&&!currentFileName){currentFileName=s.selected;if($('tabfile').checked)sourceLabel(currentFileName);updateSpectrum();}
 if(active&&r.warning)msg('Recording warning: '+r.warning,true);
 }catch(e){/* app closing */}
}
async function quitApp(){if(confirm('Quit SSB Speech Lab?')){try{await api('/api/quit','POST',{});}catch(e){}window.close();}}
