/* Digital-mode UI subsystem. Adds to the base app. */
let digitalLastFldigiRaw='';
let digitalChannels={},digitalPreviousChannels={},digitalResetBusy=false,digitalPollBusy=false,digitalDecodeEpoch=0,digitalFeedGeneration=0,digitalFeedQueue=[],digitalFeedPumping=false;
// CW text that is not final yet, by channel ('' for a single decoder). Its last letters may still change.
let digitalPending={};
function digitalIsMulti(){return String($('digital-mode')?.value||'').endsWith('_multi');}
/* The transcript as one string: a single decoder stream, or the per-channel
   text of the multi decoder. The remote page mirrors exactly this, so it must
   not read digitalTextRaw alone (that is empty in multi mode). */
function digitalTranscriptText(format=(text,pending)=>text+pending){
 if(!digitalIsMulti())return format(digitalTextRaw,digitalPending['']||'');
 return Object.keys(digitalChannels).sort((a,b)=>Number(a)-Number(b))
  .map(hz=>format(`[${hz} Hz] ${digitalChannels[hz]}`,digitalPending[hz]||'')).join('\n');
}
function renderDigitalText(){
 const el=$('digital-text');if(!el)return;
 const safe=text=>text.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
 el.innerHTML=digitalTranscriptText((text,pending)=>
  safe(text).replace(CALL_RE,m=>'<mark class="call">'+m+'</mark>')+(pending?'<span class="pending">'+safe(pending)+'</span>':''));
 el.scrollTop=el.scrollHeight;
}
let digitalWpmTimer=null;
function digitalWpmHint(v){clearTimeout(digitalWpmTimer);digitalWpmTimer=setTimeout(()=>{api('/api/digital/wpm','POST',{wpm:Number(v)}).catch(()=>{});},350);}
function shiftBand(d){
 const lo=$('band_low'),hi=$('band_high');
 let a=Number(lo.value)+d,b=Number(hi.value)+d;
 if(a<80){b+=80-a;a=80;}
 if(b>3800){a-=b-3800;b=3800;}
 lo.value=Math.max(80,Math.round(a));hi.value=Math.min(3800,Math.round(b));
 updateControl(lo);updateControl(hi);drawSpectrum();
}
/* Everything about a mode that is pure DOM: body class, header buttons, panels,
   presets and the band viewport. It runs on the host AND on a remote page, so a
   remote view mirrors the host without starting a decoder or touching audio. */
function placeSignalChain(digital){
 const anchor=$(digital?'digital-panel':'workspace-top');
 const flow=$('signal-path'),panels=$('stage-panels');
 if(!anchor||!flow||!panels)return;
 if(anchor.nextElementSibling!==flow||flow.nextElementSibling!==panels)anchor.after(flow,panels);
}
const RADIO_BAND_MEMORY_KEY='ssbRadioBandMemoryV1';
let radioBandMemoryRestoreDepth=0,radioBandMemoryExplicitSwitch=false;
let radioBandMemoryFrequencyTimer=null,radioBandMemoryPendingFrequency=null,radioBandMemorySettingsTimer=null;
function readRadioBandMemory(){
 try{
  const value=JSON.parse(localStorage.getItem(RADIO_BAND_MEMORY_KEY)||'null');
  if(value&&value.version===1&&value.bands&&typeof value.bands==='object')return value;
 }catch(e){}
 return {version:1,lastBand:'',bands:{}};
}
function radioBandMemoryFor(name){
 if(!Array.isArray(RIG_BANDS)||!RIG_BANDS.some(b=>b.name===name))return null;
 return readRadioBandMemory().bands[name]||null;
}
function writeRadioBandMemory(value){
 if(remotePage())return;
 try{localStorage.setItem(RADIO_BAND_MEMORY_KEY,JSON.stringify(value));}catch(e){}
}
function flushRadioBandMemoryFrequency(){
 if(radioBandMemoryFrequencyTimer){clearTimeout(radioBandMemoryFrequencyTimer);radioBandMemoryFrequencyTimer=null;}
 const pending=radioBandMemoryPendingFrequency;radioBandMemoryPendingFrequency=null;
 if(!pending||remotePage())return;
 const memory=readRadioBandMemory(),old=memory.bands[pending.name]||{},changedLast=memory.lastBand!==pending.name;
 memory.lastBand=pending.name;
 if(old.frequency!==pending.hz){memory.bands[pending.name]={...old,frequency:pending.hz};writeRadioBandMemory(memory);}
 else if(changedLast)writeRadioBandMemory(memory);
}
function scheduleRadioBandMemoryFrequency(hz=live.rigHz){
 if(remotePage()||!Number.isFinite(hz))return;
 const band=rigBandFor(hz);if(!band)return;
 radioBandMemoryPendingFrequency={name:band.name,hz};
 if(radioBandMemoryFrequencyTimer)clearTimeout(radioBandMemoryFrequencyTimer);
 radioBandMemoryFrequencyTimer=setTimeout(flushRadioBandMemoryFrequency,250);
}
function rememberRadioBandSettings(hz=live.rigHz){
 if(remotePage()||radioBandMemoryRestoreDepth||!Number.isFinite(hz))return;
 flushRadioBandMemoryFrequency();
 const band=rigBandFor(hz);if(!band)return;
 const memory=readRadioBandMemory(),old=memory.bands[band.name]||{},changedLast=memory.lastBand!==band.name;
 const state={...old,frequency:hz,mode:appMode==='digital'?'digital':'ssb',
  digitalMode:$('digital-mode')?.value||old.digitalMode||null,
  ifSideband:$('if-sideband')?.value||old.ifSideband||'auto',
  settings:{rxGainVersion:1,order:chainOrder(),options:options()}};
 memory.lastBand=band.name;
 if(JSON.stringify(old)!==JSON.stringify(state)){memory.bands[band.name]=state;writeRadioBandMemory(memory);}
 else if(changedLast)writeRadioBandMemory(memory);
}
function scheduleRadioBandMemorySettings(){
 if(remotePage()||radioBandMemoryRestoreDepth)return;
 if(radioBandMemorySettingsTimer)clearTimeout(radioBandMemorySettingsTimer);
 radioBandMemorySettingsTimer=setTimeout(()=>{radioBandMemorySettingsTimer=null;rememberRadioBandSettings();},300);
}
function hasRadioBandMemorySettings(hz=live.rigHz){
 const memory=readRadioBandMemory(),band=Number.isFinite(hz)?rigBandFor(hz):null;
 const state=memory.bands[band?.name||memory.lastBand];
 return !!(state&&(state.settings||state.mode||state.digitalMode));
}
function beginRadioBandMemorySwitch(){
 if(radioBandMemoryExplicitSwitch)return false;
 radioBandMemoryExplicitSwitch=true;return true;
}
function endRadioBandMemorySwitch(){radioBandMemoryExplicitSwitch=false;}
function isRadioBandMemoryRestoring(){return radioBandMemoryRestoreDepth>0;}
async function restoreRadioBandContext(name){
 const saved=radioBandMemoryFor(name);if(!saved||remotePage())return null;
 radioBandMemoryRestoreDepth++;
 try{
  if(['ssb','digital'].includes(saved.mode)&&saved.mode!==appMode)await setAppMode(saved.mode);
  const modeControl=$('digital-mode');
  if(appMode==='digital'&&saved.digitalMode&&modeControl&&[...modeControl.options].some(o=>o.value===saved.digitalMode)&&modeControl.value!==saved.digitalMode){
   modeControl.value=saved.digitalMode;
   if(typeof digitalModeChanged==='function')await digitalModeChanged();
  }
  const sidebandControl=$('if-sideband');
  if(saved.ifSideband&&sidebandControl&&['auto','usb','lsb'].includes(saved.ifSideband)&&sidebandControl.value!==saved.ifSideband){
   sidebandControl.value=saved.ifSideband;
   if(typeof ifSidebandChanged==='function')ifSidebandChanged();
  }
  if(saved.settings&&saved.settings.options&&typeof applyPreset==='function')applyPreset(saved.settings,true);
 }finally{radioBandMemoryRestoreDepth--;}
 return saved;
}
function applyAppModeVisual(mode){
 const previous=appMode;
 const digital=mode==='digital';
 appMode=digital?'digital':'ssb';
 document.body.classList.toggle('digital-mode',digital);
 if(typeof restoreGateMode==='function')restoreGateMode(previous,appMode);
 $('mode-ssb').classList.toggle('active',!digital);
 $('mode-digital').classList.toggle('active',digital);
 $('digital-panel').hidden=!digital;
 placeSignalChain(digital);
 $('band-presets-ssb').classList.toggle('hidden',digital);
 $('band-presets-digital').classList.toggle('hidden',!digital);
 // The 10 m window differs by mode, so rebuild the band controls now.
 if(typeof refreshBandControls==='function')refreshBandControls();
 if(typeof refreshProcessingPanels==='function')refreshProcessingPanels();
}
async function setAppMode(mode){
 mode=mode==='digital'?'digital':'ssb';
 if(remotePage()){
  if(mode===appMode)return;
  remoteCommand({type:'app_mode',value:mode});
  applyAppModeVisual(mode);
  return;
 }
 if(mode===appMode)return;
 applyAppModeVisual(mode);
 const digital=mode==='digital';
 // Never carry buffered speech gating into CW/PSK/RTTY, even if no stage toggle follows.
 if(digital&&$('vad-mode')?.value==='qso')stopVad();
 // Apply the shared output mode even if no receiver switch changes.
 if(typeof sendLiveSettings==='function')sendLiveSettings();
 if(typeof syncBandButtons==='function')syncBandButtons();
 if(typeof applyIfSideband==='function')applyIfSideband();
 if(digital){
  savedBlanker=$('enable_blanker').checked;
  // Preserve Morse elements: digital mode starts without impulse blanking.
  // This is only the mode default; the user can deliberately re-enable it.
  if(savedBlanker){$('enable_blanker').checked=false;toggleStage($('enable_blanker'));}
  savedNotch=$('enable_notch').checked;savedSolar=$('solar_comb').checked;
  if($('enable_notch').checked){$('enable_notch').checked=false;toggleStage($('enable_notch'));}
  if($('solar_comb').checked){$('solar_comb').checked=false;solarCombChanged();}
  try{await digitalLoad();}catch(e){$('digital-status').textContent='Digital setup failed: '+e.message;}
  try{await usbDevices();}catch(e){}
  if(!digitalPoll)digitalPoll=setInterval(digitalPollText,400);
  if(digitalFeedStreamWanted())await digitalFeedStart();else await digitalStart();
  if(Number.isFinite(live.rigHz))applyRadioSideband(live.rigHz);
 }else{
  await digitalStop();
  if(digitalPoll){clearInterval(digitalPoll);digitalPoll=null;}
  // Restore the prior SSB setting even if digital mode was overridden.
  if($('enable_blanker').checked!==savedBlanker){
   $('enable_blanker').checked=savedBlanker;
   toggleStage($('enable_blanker'));
  }
  if(savedNotch&&!$('enable_notch').checked){$('enable_notch').checked=true;toggleStage($('enable_notch'));}
  if(savedSolar&&!$('solar_comb').checked){$('solar_comb').checked=true;solarCombChanged();}
  if(Number.isFinite(live.rigHz))applyRadioSideband(live.rigHz);
  if($('vad-mode')?.value==='qso')postOutputSettings();
 }
 await syncRxOutput();
 if(typeof scheduleRadioBandMemorySettings==='function')scheduleRadioBandMemorySettings();
}
function setBandEdges(a,b){
 a=Math.max(80,Math.min(2900,Math.round(a)));b=Math.max(a+10,Math.min(3000,Math.round(b)));
 if(typeof remoteCommand==='function')remoteCommand({type:'band',low:a,high:b});
 $('band_low').value=a;$('band_high').value=b;
 updateControl($('band_low'));updateControl($('band_high'));syncBandCentre();if(typeof syncBandButtons==='function')syncBandButtons();drawSpectrum();
}
function setDigitalBand(w){
 if(typeof remoteCommand==='function'&&remoteCommand({type:'digital_band',value:w}))return;
 const cur=(Number($('band_low').value)+Number($('band_high').value))/2;
 // Narrowing from a voice-width filter: use the usual CW pitch, not the middle (about 1500 Hz).
 // Never search for a signal here: only the operator chooses which one to receive.
 const wide=Number($('band_high').value)-Number($('band_low').value)>1000;
 const c=wide&&builtInCwSelected()?700:Number.isFinite(cur)&&cur>0?cur:700;
 let [a,b]=bandAround(c,w);
 if(b>3000){b=3000;a=Math.max(80,b-w);}
 $('band_low').value=a;$('band_high').value=b;
 updateControl($('band_low'));updateControl($('band_high'));syncBandCentre();if(typeof syncBandButtons==='function')syncBandButtons();drawSpectrum();
}
async function digitalLoad(){
 const s=await api('/api/digital/status');
 const previous=$('digital-mode').value,keep=fldigiMode(previous)?'fldigi':previous;
 $('digital-mode').innerHTML=s.modes.map(m=>{
  const missing=/^not /.test(m.decoder||'');
  return `<option value="${m.id}">${m.label}${missing?' — '+m.decoder:''}</option>`;
 }).join('');
 if(keep&&[...$('digital-mode').options].some(o=>o.value===keep))$('digital-mode').value=keep;
 else if(!digitalModeTouched){
  const multi=s.modes.find(m=>m.id==='cw_deepcw_multi'&&m.decoder==='DeepCW multi');
  $('digital-mode').value=multi?'cw_deepcw_multi':'cw_deepcw';
 }
 $('digital-tools').textContent='fldigi '+(s.tools.fldigi?(s.fldigi&&s.fldigi.available?'running'+(s.fldigi.mode?' ['+s.fldigi.mode+']':''):'installed, not running'):'missing')+' · multimon-ng '+(s.tools.multimon_ng?'installed':'missing')+' · JS8Call '+(s.tools.js8call?'installed':'missing')+' · WSJT-X '+(s.tools.wsjtx?'installed':'missing')+' · flrig '+(s.ptt.available?'connected':'installed, not running');
 const btns=[];
 if(!s.tools.js8call)btns.push('<button type="button" onclick="installTool(\'js8call\')">Install JS8Call</button>');
 $('digital-launch').innerHTML=btns.join(' ');
 digitalTxState(s.tx);syncDigitalControls();updateFldigiMode(s);
}
async function digitalStart(preserveText=false){
 const mode=$('digital-mode').value,viaFldigi=fldigiMode(mode);
 // A remote page has no capture and no decoder: the host runs both.
 if(remotePage()){
  remoteCommand({type:'digital_start',...digitalSettings()});
  $('digital-status').textContent='Starting decoder on host…';
  return;
 }
 if(viaFldigi){
  $('digital-status').textContent='Starting fldigi…';
  try{await queueDigitalStop();}catch(e){}
 }
 if(!viaFldigi&&digitalFeedStreamWanted()){await digitalFeedStart(preserveText);return;}
 if(!viaFldigi&&!live.playing&&!currentFileName){await usbStart();return;}
 if(!viaFldigi&&live.playing){
  if(!preserveText){digitalCursor=0;digitalTextRaw='';digitalChannels={};digitalPreviousChannels={};renderDigitalText();}
  $('digital-status').textContent='Stop the live monitor first: the browser holds the audio device.';
  $('digital-input').textContent='Input: live audio (browser)';
  return;
 }
 try{
  const r0=await api('/api/digital/start','POST',{...digitalSettings(),file:viaFldigi?null:(currentFileName||null),device:viaFldigi||currentFileName?null:($('usb-monitor-device')?.value||null),mode:viaFldigi?'fldigi':mode});
  $('digital-status').textContent='Decoding '+digitalModeLabel()+' via '+(r0.decoder||'DeepCW')+'…';
  digitalLoad().catch(()=>{});
  $('digital-input').textContent=viaFldigi?'Input: fldigi audio device (BlackHole when routed)':'Input: '+(currentFileName?currentFileName+' (file)':(($('usb-monitor-device').selectedOptions[0]?.text)||'system default'));
  if(!preserveText){digitalCursor=0;digitalTextRaw='';digitalChannels={};digitalPreviousChannels={};renderDigitalText();}
 }catch(e){$('digital-status').textContent='Start failed: '+e.message;}
}
async function digitalStop(){
 if(remotePage()){
  remoteCommand({type:'digital_stop'});
  $('digital-status').textContent='Decode stopped on host.';
  return;
 }
 digitalFeedStop(false);if(digitalFeedStarting)await digitalFeedStarting;
 try{await queueDigitalStop();}catch(e){}
 $('digital-status').textContent='Decode stopped.';
}
async function installTool(name){
 $('digital-status').textContent='Installing '+name+'… downloading, this can take a few minutes.';
 try{
  const r=await api('/api/digital/install','POST',{tool:name});
  $('digital-status').textContent=r.installed?name+' installed at '+r.path:'Install did not complete.';
  await digitalLoad();
 }catch(e){$('digital-status').textContent='Install failed: '+e.message;}
}
async function launchTool(name){
 try{
  await api('/api/digital/launch','POST',{tool:name});
  $('digital-status').textContent='Launching '+name+'… enable its XML-RPC option in its own settings.';
  setTimeout(()=>{digitalLoad().catch(()=>{});},3000);
 }catch(e){$('digital-status').textContent='Launch failed: '+e.message;}
}
function fldigiMode(mode){return mode==='fldigi'||mode==='cw'||mode==='olivia';}
function nativeModem(mode){return /^(psk|qpsk|rtty)/.test(mode);}
function digitalSettings(){const mode=$('digital-mode').value;return {mode,wpm:Number($('digital-wpm').value),tone_hz:Number($('digital-tone').value)||1000,lo:Number($('band_low').value)||null,hi:Number($('band_high').value)||null,reverse:mode.startsWith('qpsk')&&$('digital-reverse').checked,qpsk_tracking:mode.startsWith('qpsk')&&$('digital-qpsk-track').checked,auto_tune:/^(psk|qpsk)/.test(mode)||mode==='rtty'?$('digital-auto-tune').checked:false};}
function syncDigitalControls(){const mode=$('digital-mode').value;const native=nativeModem(mode),qpsk=mode.startsWith('qpsk');$('digital-native-controls').hidden=!native;$('digital-qpsk-controls').hidden=!qpsk;$('digital-auto-tune').disabled=!(mode==='rtty'||/^(psk|qpsk)/.test(mode));$('digital-wpm').disabled=native||fldigiMode(mode);$('digital-send').disabled=fldigiMode(mode);$('fldigi-mode-status').hidden=!fldigiMode(mode);$('fldigi-audio-control').hidden=!fldigiMode(mode);}
async function digitalModeChanged(){digitalModeTouched=true;syncDigitalControls();if(appMode==='digital')await digitalReset(true);await syncRxOutput();if(typeof scheduleRadioBandMemorySettings==='function')scheduleRadioBandMemorySettings();}
function digitalModeLabel(){
 const option=$('digital-mode').selectedOptions[0];
 return option?option.textContent:$('digital-mode').value;
}
function digitalFeedStreamWanted(){
 // Only the host has a browser capture to feed; a remote page never does.
 if(remotePage())return false;
 return appMode==='digital'&&live.playing&&!fldigiMode($('digital-mode').value)&&!!live.procAnalyser&&!!live.silent;
}
async function pumpDigitalFeed(epoch){
 if(digitalFeedPumping)return;digitalFeedPumping=true;
 try{
  while(digitalFeedStarted&&epoch===digitalFeedGeneration&&digitalFeedQueue.length){
   // Send everything that is waiting: one request per block cannot keep up on a busy computer.
   const blocks=digitalFeedQueue;digitalFeedQueue=[];const request=api('/api/digital/feed','POST',new Blob(blocks));digitalFeedInFlight=request;
   try{await request;}finally{if(digitalFeedInFlight===request)digitalFeedInFlight=null;}
  }
 }catch(e){if(epoch===digitalFeedGeneration){digitalFeedStarted=false;digitalFeedQueue=[];digitalFeedDetach();$('digital-status').textContent='Decoder feed failed: '+e.message+' — Reset decode to retry.';}}
 finally{digitalFeedPumping=false;if(digitalFeedStarted&&digitalFeedQueue.length)pumpDigitalFeed(digitalFeedGeneration);}
}
function digitalFeedAttach(){
 if(live.feedNode||!digitalFeedStreamWanted())return;
 live.feedNode=live.ctx.createScriptProcessor(2048,1,1);
 live.feedNode.onaudioprocess=e=>{
  if(!digitalFeedStarted||appMode!=='digital')return;
  // 48 blocks are 2 s of audio.
  if(digitalFeedQueue.length>=48){digitalFeedStop();$('digital-status').textContent='Digital audio backlog — Reset decode to retry.';return;}
  digitalFeedQueue.push(new Float32Array(e.inputBuffer.getChannelData(0)).buffer);pumpDigitalFeed(digitalFeedGeneration);
 };
 live.procAnalyser.connect(live.feedNode);live.feedNode.connect(live.silent);
}
function digitalFeedDetach(){
 if(!live.feedNode)return;
 try{live.procAnalyser.disconnect(live.feedNode);}catch(e){}
 try{live.feedNode.disconnect();}catch(e){}
 live.feedNode.onaudioprocess=null;live.feedNode=null;
}
let digitalFeedStarting=null,digitalStopPending=Promise.resolve(),digitalFeedInFlight=null;
let digitalRxRecoveryAt=0,digitalRxRecoveries=0,digitalRxHealthyAt=0,digitalRxRecovering=false;
function queueDigitalStop(){
 const inFlight=digitalFeedInFlight;
 digitalStopPending=digitalStopPending.catch(()=>{}).then(async()=>{if(inFlight)await inFlight.catch(()=>{});await api('/api/digital/stop','POST');});
 return digitalStopPending;
}
async function digitalFeedStart(preserveText=false){
 if(digitalFeedStarted||!digitalFeedStreamWanted())return;
 if(digitalFeedStarting)return digitalFeedStarting;
 const epoch=++digitalFeedGeneration;
 digitalFeedStarting=(async()=>{try{
  await queueDigitalStop();
  if(epoch!==digitalFeedGeneration)return;
  // The stream is already band-filtered, and the filter can move while decoding.
  const rs=await api('/api/digital/start','POST',{...digitalSettings(),lo:null,hi:null,stream:true});
  if(epoch!==digitalFeedGeneration){await queueDigitalStop();return;}
  digitalCursor=0;
  if(!preserveText){digitalTextRaw='';digitalChannels={};digitalPreviousChannels={};renderDigitalText();}
  digitalFeedStarted=true;digitalFeedAttach();
  $('digital-status').textContent='Decoding '+digitalModeLabel()+' via '+(rs.decoder||'built in')+'…';
 }catch(e){digitalFeedDetach();$('digital-status').textContent='Feed start failed: '+e.message;}
 finally{digitalFeedStarting=null;}})();
 return digitalFeedStarting;
}
function digitalFeedStop(stopServer=true){
 ++digitalFeedGeneration;digitalFeedStarted=false;digitalFeedQueue=[];digitalFeedAgc=0;digitalFeedDetach();
 if(stopServer)return queueDigitalStop().catch(()=>{});
}
async function digitalReset(clearText=false){
 if(remotePage()){remoteCommand({type:'digital_reset',...digitalSettings(),clearText:!!clearText});$('digital-status').textContent='Decoder reset on host.';return;}
 if(digitalResetBusy)return;digitalResetBusy=true;++digitalDecodeEpoch;digitalPending={};
 if(!digitalRxRecovering){digitalRxRecoveries=0;digitalRxHealthyAt=0;}
 try{
  digitalFeedStop(false);
  if(digitalFeedStarting)await digitalFeedStarting;
  await queueDigitalStop().catch(()=>{});
  if(clearText){digitalTextRaw='';digitalChannels={};digitalPreviousChannels={};renderDigitalText();}
  else if(digitalIsMulti())digitalPreviousChannels={...digitalChannels};
  digitalCursor=0;
  if(appMode==='digital')await digitalStart(!clearText);
 }finally{digitalResetBusy=false;}
}
function updateFldigiMode(s){
 const selected=fldigiMode($('digital-mode').value),f=s.fldigi||{};
 const el=$('fldigi-mode-status');if(!el)return;
 el.hidden=!selected;
 if(selected){digitalLastFldigiRaw=f.available?String(f.mode||''):'';el.textContent=f.available?'fldigi modem: '+(digitalLastFldigiRaw||'unknown'):'fldigi: XML-RPC not connected';}
}
function builtInCwSelected(){return /^cw_deepcw(?:_multi)?$/.test($('digital-mode').value);}
async function checkCwReceive(session){
 if(!builtInCwSelected()||!digitalFeedStreamWanted()||digitalResetBusy||digitalFeedStarting||digitalRxRecovering)return;
 const diag=$('digital-rx-health');
 const now=Date.now(),active=session?.status==='running'&&session.mode===$('digital-mode').value&&session.device==='stream';
 const audio=session?.audio||{};
 if(diag){const db=Number.isFinite(audio.rms_dbfs)?audio.rms_dbfs.toFixed(1)+' dBFS':'—';diag.textContent='CW RX: '+(active?'running':'stopped')+' · AF '+db+' · '+(Number(audio.samples_processed||0)/48000).toFixed(1)+' s processed · queue '+(audio.queued_blocks||0)+(session?.error?' · '+session.error:'');}
 const problem=!active||!digitalFeedStarted||audio.stale===true;
 if(!problem){if(!digitalRxHealthyAt)digitalRxHealthyAt=now;if(now-digitalRxHealthyAt>15000)digitalRxRecoveries=0;return;}
 digitalRxHealthyAt=0;
 const reason=session?.error||(!active?'decoder worker stopped':!digitalFeedStarted?'audio feed stopped':'no audio received');
 $('digital-status').textContent='CW RX: '+reason;
 if(digitalRxRecoveries>=2){$('digital-status').textContent+=' — Reset decode to retry.';return;}
 if(now-digitalRxRecoveryAt<5000)return;
 digitalRxRecovering=true;digitalRxRecoveryAt=now;digitalRxRecoveries++;
 try{await digitalReset(false);}
 finally{digitalRxRecovering=false;}
}
async function digitalPollText(){
 if(digitalResetBusy||digitalPollBusy)return;
 digitalPollBusy=true;const epoch=digitalDecodeEpoch;
 try{
  const r=await api('/api/digital/text?since='+digitalCursor);
  const cw=builtInCwSelected();
  const s=await api(cw?'/api/digital/rx-status':'/api/digital/status');
  if(digitalResetBusy||epoch!==digitalDecodeEpoch)return;
  if(digitalIsMulti()){
   digitalChannels={...digitalPreviousChannels};digitalPending={};
   (s.channels||[]).forEach(c=>{digitalPending[c.hz]=c.pending||'';digitalChannels[c.hz]=(digitalPreviousChannels[c.hz]||'')+c.text;});
   digitalCursor=r.seq;
   renderDigitalText();
  }else if(r.entries.length||(r.pending||'')!==(digitalPending['']||'')){
   digitalPending={'':r.pending||''};
   if(r.entries.length){digitalTextRaw+=r.entries.map(e=>e.text).join('');digitalCursor=r.seq;}
   renderDigitalText();
  }
  digitalTxState(s.tx);
  if(cw){await checkCwReceive(s.session);if(!digitalFreqManual&&Number.isFinite(live.rigHz))$('digital-freq').value=(live.rigHz/1e6).toFixed(3);}else{const diag=$('digital-rx-health');if(diag)diag.textContent='';updateFldigiMode(s);}
  if(s.ptt&&s.ptt.vfo_hz&&!digitalFreqManual)$('digital-freq').value=(s.ptt.vfo_hz/1e6).toFixed(3);
 }catch(e){if(builtInCwSelected()&&$('digital-rx-health'))$('digital-rx-health').textContent='CW RX status unavailable: '+e.message;}finally{digitalPollBusy=false;}
}
function digitalTxState(tx){
 $('digital-tx').classList.toggle('active',!!tx.active);
 $('digital-tx').textContent=tx.active?('TX '+Math.round(tx.elapsed)+'s'):'TX';
 if(tx.error)$('digital-status').textContent=tx.error;
}
async function digitalSend(){
 const text=$('digital-tx-text').value.trim();if(!text)return;
 if(fldigiMode($('digital-mode').value)){$('digital-status').textContent='Transmit directly from fldigi.';return;}
 if(remotePage()){
  // The host owns the transmitter, so the text is transmitted there.
  remoteCommand({type:'digital_send',text});
  $('digital-tx-text').value='';
  $('digital-status').textContent='Sent to host…';
  return;
 }
 try{
  digitalTextSent=true;
  await api('/api/digital/tx','POST',{text,mode:$('digital-mode').value,wpm:Number($('digital-wpm').value),tone_hz:nativeModem($('digital-mode').value)?Number($('digital-tone').value):700,ptt:$('digital-ptt').checked});
  digitalTextRaw+='\nTX ▸ '+text+'\n';
  renderDigitalText();
  $('digital-tx-text').value='';
  $('digital-status').textContent='Transmitting…';
 }catch(e){$('digital-status').textContent='TX failed: '+e.message;}
}
async function digitalAbort(){
 if(remotePage()){remoteCommand({type:'digital_abort'});return;}
 try{await api('/api/digital/tx/stop','POST',{});}catch(e){}
}
function digitalKey(e){if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();digitalSend();}if(e.key==='Escape'){e.preventDefault();digitalAbort();}}
async function digitalLog(){
 const call=$('digital-call').value.trim();
 if(!call){$('digital-status').textContent='Enter a callsign first.';return;}
 if(fldigiMode($('digital-mode').value)&&!digitalLastFldigiRaw){$('digital-status').textContent='Cannot log: fldigi modem unknown.';return;}
 try{
  await api('/api/digital/log','POST',{call,freq:Number($('digital-freq').value)||14.0,mode:(fldigiMode($('digital-mode').value)?digitalLastFldigiRaw:$('digital-mode').value).toUpperCase(),rst_sent:$('digital-rst').value||'599',rst_rcvd:$('digital-rst').value||'599'});
  $('digital-status').textContent='Logged '+call+' to RumLogNG.';
 }catch(e){$('digital-status').textContent='Log failed: '+e.message;}
}
document.addEventListener('keydown',e=>{if(appMode==='digital'&&e.key==='Escape')digitalAbort();});
