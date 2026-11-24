/* Digital-mode UI subsystem. Adds to the base app. */
let digitalLastFldigiRaw='';
let digitalChannels={};
let digitalPskMod='bpsk', digitalPskRate=31, digitalToneManual=false, digitalTxToneManual=false;
let digitalReceiverTone=null, digitalFeedTap=null;
let oliviaReceiver=null;
function digitalOliviaMode(){return /^olivia_\d+_\d+$/.test($('digital-mode').value);}
let digitalFeedTail=Promise.resolve(), digitalFeedPending=0, digitalFeedGeneration=0;
function digitalSelectedMode(){
 const mode=$('digital-mode').value;
 return mode==='psk'?(digitalPskMod==='qpsk'?'qpsk':'psk')+String(digitalPskRate):mode;
}
function digitalNativeMode(){return ['psk','rtty'].includes($('digital-mode').value);}
function digitalQpskTracking(){return digitalSelectedMode().startsWith('qpsk')&&!!$('digital-qpsk-tracking')?.checked;}
function digitalPskRefresh(){
 const isPsk=$('digital-mode').value==='psk';
 const options=$('digital-psk-options');if(options)options.hidden=!isPsk;
 const speed=$('digital-cw-speed');
 if(speed)speed.hidden=!/^(cw|cw_deepcw|cw_deepcw_multi)$/.test($('digital-mode').value);
 const polarity=$('digital-qpsk-options');if(polarity)polarity.hidden=!(isPsk&&digitalPskMod==='qpsk');
 for(const [name,pressed] of [['bpsk',digitalPskMod==='bpsk'],['qpsk',digitalPskMod==='qpsk'],
                              ['31',digitalPskRate===31],['63',digitalPskRate===63]]){
  const b=$('digital-psk-'+name);if(!b)continue;
  b.classList.toggle('active',pressed);b.setAttribute('aria-pressed',String(pressed));
 }
 if(typeof digitalPreviewRefresh==='function')digitalPreviewRefresh();
}
function digitalModeChanged(){
 digitalModeTouched=true;
 if(digitalOliviaMode()&&!digitalToneManual)$('digital-tone').value='1500';
 if(digitalNativeMode()&&!digitalToneManual)$('digital-tone').value='1000';
 if(digitalNativeMode()&&!digitalTxToneManual)$('digital-tx-tone').value='1000';
 digitalPskRefresh();
 if(appMode==='digital')digitalReset(true);
}
function digitalPskChoose(type,value){
 if(type==='mod')digitalPskMod=value==='qpsk'?'qpsk':'bpsk';
 if(type==='rate')digitalPskRate=Number(value)===63?63:31;
 digitalPskRefresh();
 if(appMode==='digital')digitalReset(true);
}
function digitalToneHzClamp(value){
 const n=Number(value);
 return Number.isFinite(n)?Math.round(Math.max(200,Math.min(2900,n))):1000;
}
function digitalToneHz(){return digitalToneHzClamp($('digital-tone')?.value);}
function digitalTxToneHz(){return digitalToneHzClamp($('digital-tx-tone')?.value);}
function digitalTxToneEditing(){
 digitalTxToneManual=true;
 if(typeof digitalPreviewRefresh==='function')digitalPreviewRefresh();
}
function digitalTxToneCommit(){
 const tone=digitalTxToneHz();
 $('digital-tx-tone').value=String(tone);
 digitalTxToneManual=true;
 if(typeof digitalPreviewRefresh==='function')digitalPreviewRefresh();
}
function digitalTxMatchRx(){
 $('digital-tx-tone').value=String(digitalToneHz());
 digitalTxToneCommit();
}
function digitalToneEditing(){
 digitalToneManual=true;
 if(typeof digitalPreviewRefresh==='function')digitalPreviewRefresh();
}
// Click anywhere inside an Olivia transmission: acquire its occupied band
// over multiple FFT frames before changing mode or restarting the receiver.
let oliviaAcquireGeneration=0;
async function digitalOliviaAcquire(clickedHz){
 const generation=++oliviaAcquireGeneration;
 const mode=digitalSelectedMode(),a=live.analyser,ctx=live.ctx;
 if(!digitalOliviaMode()||!live.playing||!a||!ctx){
  $('digital-status').textContent='Start the live audio monitor to acquire Olivia.';return;
 }
 const status=$('digital-rx-lock');
 if(status)status.textContent='Measuring Olivia centre and bandwidth near '+Math.round(clickedHz)+' Hz…';
 const frames=[];
 const raw=new Float32Array(a.frequencyBinCount);
 for(let i=0;i<28;i++){
  if(generation!==oliviaAcquireGeneration||mode!==digitalSelectedMode()||!live.playing)return;
  a.getFloatFrequencyData(raw);
  frames.push(new Float32Array(raw));
  await new Promise(resolve=>setTimeout(resolve,65));
 }
 const {acquireOlivia}=await import('/olivia-acquire.mjs');
 if(generation!==oliviaAcquireGeneration||mode!==digitalSelectedMode()||!live.playing)return;
 const width=Number(mode.split('_')[2]);
 const result=acquireOlivia(frames,ctx.sampleRate,a.fftSize,clickedHz,width);
 if(!result){
  if(status)status.textContent='No clear Olivia band around '+Math.round(clickedHz)+' Hz; try clicking during transmission or tune RX manually.';
  return;
 }
 const requestedTones=Number(mode.split('_')[1]);
 const tones=result.bandwidth===width?requestedTones:result.suggestedTones;
 const next='olivia_'+tones+'_'+result.bandwidth;
 const options=[...$('digital-mode').options];
 if(!options.some(o=>o.value===next)){
  if(status)status.textContent='Detected '+result.bandwidth+' Hz Olivia-like signal, but this mode is not available.';
  return;
 }
 $('digital-mode').value=next;
 $('digital-tone').value=String(result.carrier);
 digitalToneManual=true;digitalReceiverTone=null;
 digitalPskRefresh();
 if(typeof digitalPreviewRefresh==='function')digitalPreviewRefresh();
 if(status)status.textContent='Olivia acquired: '+result.carrier+' Hz · '+result.bandwidth+' Hz wide (observed '+result.measuredHz+' Hz, contrast '+result.confidenceDb+' dB). Verify tone count.';
 if(appMode==='digital'){
  await digitalReset(false);
  if(status)status.textContent='Olivia RX '+result.carrier+' Hz · '+tones+'/'+result.bandwidth+' (observed '+result.measuredHz+' Hz, contrast '+result.confidenceDb+' dB)';
 }
}
async function digitalToneCommit(){
 const field=$('digital-tone');if(!field)return;
 const tone=digitalToneHz();
 field.value=String(tone);
 digitalToneManual=true;
 if(typeof digitalPreviewRefresh==='function')digitalPreviewRefresh();
 if((digitalNativeMode()||digitalOliviaMode())&&appMode==='digital'&&tone!==digitalReceiverTone){
  digitalReceiverTone=tone;
  await digitalReset(false);
  $('digital-status').textContent='RX centre set to '+tone+' Hz; decoder resynchronized (TX unchanged).';
 }
}

function digitalIsMulti(){return String($('digital-mode')?.value||'').endsWith('_multi');}
/* The transcript as one string: a single decoder stream, or the per-channel
   text of the multi decoder. The remote page mirrors exactly this, so it must
   not read digitalTextRaw alone (that is empty in multi mode). */
function digitalTranscriptText(){
 if(!digitalIsMulti())return digitalTextRaw;
 return Object.keys(digitalChannels).sort((a,b)=>Number(a)-Number(b))
  .map(hz=>`[${hz} Hz] ${digitalChannels[hz]}`).join('\n');
}
function renderDigitalText(){
 const el=$('digital-text');if(!el)return;
 const raw=digitalTranscriptText();
 const safe=raw.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
 const html=safe.replace(CALL_RE,m=>'<mark class="call">'+m+'</mark>');
 el.innerHTML=html;el.scrollTop=el.scrollHeight;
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
function applyAppModeVisual(mode){
 const digital=mode==='digital';
 appMode=digital?'digital':'ssb';
 document.body.classList.toggle('digital-mode',digital);
 $('mode-ssb').classList.toggle('active',!digital);
 $('mode-digital').classList.toggle('active',digital);
 $('digital-panel').hidden=!digital;
 $('band-presets-ssb').classList.toggle('hidden',digital);
 $('band-presets-digital').classList.toggle('hidden',!digital);
 // The 10 m window differs by mode, so rebuild the band controls now.
 if(typeof refreshBandControls==='function')refreshBandControls();
 if(typeof digitalPreviewModeChanged==='function')digitalPreviewModeChanged(digital);
 if(typeof syncDigitalMonitorAudio==='function')syncDigitalMonitorAudio();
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
 if(typeof syncBandButtons==='function')syncBandButtons();
 if(typeof updateIfSideband==='function')updateIfSideband();
 if(typeof applyIfSideband==='function')applyIfSideband();
 // Digital must always request USB on the physical radio, even on 40/80 m
 // and before the first valid CAT frequency arrives. Do not block CW setup
 // while a disconnected or slow CI-V controller times out.
 if(typeof applyRadioSideband==='function')
  applyRadioSideband(live.rigHz).catch(()=>{});
 if(digital){
  // Keep existing blanker / notch / comb settings operational in Digital.
  // Digital decoders sample live.ifNode before all receiver filtering, so
  // optional interference suppression affects monitoring, not CW decisions.
  try{await digitalLoad();}catch(e){$('digital-status').textContent='Digital setup failed: '+e.message;}
  try{await usbDevices();}catch(e){}
  if(!digitalPoll)digitalPoll=setInterval(digitalPollText,400);
  if(digitalFeedStreamWanted())await digitalFeedStart();else await digitalStart();

 }else{
  await digitalStop();
  if(digitalPoll){clearInterval(digitalPoll);digitalPoll=null;}
  // Do not silently replace the operator's receiver-filter choices.
 }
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
 const c=Number.isFinite(cur)&&cur>0?cur:700;
 let [a,b]=bandAround(c,w);
 if(b>3000){b=3000;a=Math.max(80,b-w);}
 $('band_low').value=a;$('band_high').value=b;
 updateControl($('band_low'));updateControl($('band_high'));syncBandCentre();if(typeof syncBandButtons==='function')syncBandButtons();drawSpectrum();
}
async function digitalLoad(){
 const s=await api('/api/digital/status');
 const keep=$('digital-mode').value;
 $('digital-mode').innerHTML=s.modes.map(m=>{
  const missing=/^not /.test(m.decoder||'');
  return `<option value="${m.id}">${m.label}${missing?' — '+m.decoder:''}</option>`;
 }).join('');
 if(keep&&[...$('digital-mode').options].some(o=>o.value===keep))$('digital-mode').value=keep;
 else if(!digitalModeTouched){
  const multi=s.modes.find(m=>m.id==='cw_deepcw_multi'&&m.decoder==='DeepCW multi');
  $('digital-mode').value=multi?'cw_deepcw_multi':'cw_deepcw';
 }
 digitalPskRefresh();
 $('digital-tools').textContent='fldigi '+(s.tools.fldigi?(s.fldigi&&s.fldigi.available?'running'+(s.fldigi.mode?' ['+s.fldigi.mode+']':''):'installed, not running'):'missing')+' · multimon-ng '+(s.tools.multimon_ng?'installed':'missing')+' · JS8Call '+(s.tools.js8call?'installed':'missing')+' · WSJT-X '+(s.tools.wsjtx?'installed':'missing')+' · flrig '+(s.ptt.available?'connected':'installed, not running');
 const btns=[];
 if(!s.tools.js8call)btns.push('<button type="button" onclick="installTool(\'js8call\')">Install JS8Call</button>');
 $('digital-launch').innerHTML=btns.join(' ');
 digitalTxState(s.tx);
}
async function digitalStart(preserveText=false){
 const mode=$('digital-mode').value,viaFldigi=fldigiMode(mode);
 // A remote page has no capture and no decoder: the host runs both.
 if(remotePage()){
  remoteCommand({type:'digital_start',mode,wpm:Number($('digital-wpm').value),
                 lo:Number($('band_low').value)||null,hi:Number($('band_high').value)||null,
                 psk_mod:digitalPskMod,psk_rate:digitalPskRate,tone_hz:digitalToneHz(),
                 reverse:!!$('digital-qpsk-reverse')?.checked,
                 qpsk_tracking:digitalQpskTracking(),
                 auto_tune:!!$('digital-auto-tune')?.checked});
  $('digital-status').textContent='Starting decoder on host…';
  return;
 }
 if(digitalOliviaMode()&&!digitalFeedStreamWanted()){
  $('digital-status').textContent='Olivia RX: start the live browser audio monitor first.';return;
 }
 if(viaFldigi){
  $('digital-status').textContent='Starting fldigi…';
  try{await api('/api/digital/stop','POST');}catch(e){}
 }
 if(!viaFldigi&&digitalFeedStreamWanted()){await digitalFeedStart(preserveText);return;}
 if(!viaFldigi&&live.playing){
  if(!preserveText){digitalCursor=0;digitalTextRaw='';digitalChannels={};renderDigitalText();}
  $('digital-status').textContent='Stop the live monitor first: the browser holds the audio device.';
  $('digital-input').textContent='Input: live audio (browser)';
  return;
 }
 try{
  const r0=await api('/api/digital/start','POST',{file:currentFileName||null,device:currentFileName?null:($('usb-monitor-device')?.value||null),mode:digitalSelectedMode(),tone_hz:digitalToneHz(),reverse:!!$('digital-qpsk-reverse')?.checked,qpsk_tracking:digitalQpskTracking(),auto_tune:!!$('digital-auto-tune')?.checked,wpm:Number($('digital-wpm').value),lo:Number($('band_low').value)||null,hi:Number($('band_high').value)||null});
  $('digital-status').textContent='Decoding '+digitalModeLabel()+' via '+(r0.decoder||'DeepCW')+'…';
  digitalReceiverTone=digitalToneHz();
  digitalLoad().catch(()=>{});
  $('digital-input').textContent='Input: '+(currentFileName?currentFileName+' (file)':(($('usb-monitor-device').selectedOptions[0]?.text)||'system default'));
  if(!preserveText){digitalCursor=0;digitalTextRaw='';digitalChannels={};renderDigitalText();}
 }catch(e){$('digital-status').textContent='Start failed: '+e.message;}
}
async function digitalStop(){
 if(remotePage()){
  remoteCommand({type:'digital_stop'});
  $('digital-status').textContent='Decode stopped on host.';
  return;
 }
 digitalFeedStop();
 try{await api('/api/digital/stop','POST');}catch(e){}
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
function fldigiMode(mode){return ['cw','olivia'].includes(mode);}
function digitalModeLabel(){
 const option=$('digital-mode').selectedOptions[0];
 return $('digital-mode').value==='psk'?digitalSelectedMode().toUpperCase():(option?option.textContent:$('digital-mode').value);
}
function digitalFeedStreamWanted(){
 // Only the host has a browser capture to feed; a remote page never does.
 if(remotePage())return false;
 return appMode==='digital'&&live.playing&&!fldigiMode($('digital-mode').value)&&!!live.analyser&&!!live.silent;
}
function digitalFeedAttach(){
 if(live.feedNode||!digitalFeedStreamWanted())return;
 // Decode the radio's demodulated, PRE-suppression signal for every built-in
 // mode. Speech enhancers can erase CW dits and change PSK/RTTY timing.
 digitalFeedTap=live.analyser;
 live.feedNode=live.ctx.createScriptProcessor(8192,1,1);
 live.feedNode.onaudioprocess=e=>{
  if(!digitalFeedStarted||appMode!=='digital')return;
  const d=e.inputBuffer.getChannelData(0);
  if(typeof digitalOliviaMode==='function'&&digitalOliviaMode()){
   try{oliviaReceiver?.feed(d);}catch(e){digitalFeedStop();$('digital-status').textContent=e.message;}
   return;
  }
  const packet=new Blob([new Float32Array(d).buffer]);
  // All digital modes require uninterrupted, ordered PCM. Separate HTTP
  // requests may otherwise reach the backend out of order, even for CW.
  if(digitalFeedPending>=6){
   $('digital-status').textContent='Digital RX audio feed overrun: dropped samples. Restart decode.';
   return;
  }
  const generation=digitalFeedGeneration;
  digitalFeedPending++;
  digitalFeedTail=digitalFeedTail.catch(()=>{}).then(()=>{
   if(!digitalFeedStarted||generation!==digitalFeedGeneration)return;
   return api('/api/digital/feed','POST',packet);
  }).catch(()=>{
   if(generation===digitalFeedGeneration)
    $('digital-status').textContent='Digital RX audio feed failed. Restart decode.';
  }).finally(()=>{digitalFeedPending--;});
 };
 digitalFeedTap.connect(live.feedNode);
 live.feedNode.connect(live.silent);
}
function digitalFeedDetach(){
 if(!live.feedNode)return;
 try{digitalFeedTap?.disconnect(live.feedNode);}catch(e){}
 try{live.feedNode.disconnect();}catch(e){}
 live.feedNode.onaudioprocess=null;live.feedNode=null;digitalFeedTap=null;
}
async function digitalFeedStart(preserveText=false){
 if(digitalFeedStarted)return;
 if(!digitalFeedStreamWanted())return;
 digitalFeedAttach();
 try{
  await api('/api/digital/stop','POST').catch(()=>{});
  if(digitalOliviaMode()){
   const generation=digitalFeedGeneration, mode=digitalSelectedMode();
   const [,tones,bandwidth]=mode.split('_').map(Number);
   const {OliviaWorkerReceiver}=await import('/olivia-controller.mjs');
   if(generation!==digitalFeedGeneration||mode!==digitalSelectedMode()||!digitalFeedStreamWanted())return;
   if(!preserveText){digitalCursor=0;digitalTextRaw='';digitalChannels={};renderDigitalText();}
   const carrier=digitalToneHz();
   oliviaReceiver=new OliviaWorkerReceiver({tones,bandwidth,carrier,inputRate:live.ctx.sampleRate},r=>{
    if(generation!==digitalFeedGeneration)return;
    if(r.text){digitalTextRaw+=r.text;renderDigitalText();}
    const lock=$('digital-rx-lock');if(lock)lock.textContent='Olivia '+tones+'/'+bandwidth+' · RX '+carrier+' Hz · offset '+Math.round(r.offset||0)+' Hz · sync S/N ratio '+Number(r.snr||0).toFixed(1);
   },message=>{if(generation===digitalFeedGeneration){digitalFeedStop();$('digital-status').textContent='Olivia RX error: '+message;}});
   digitalReceiverTone=carrier;digitalFeedStarted=true;
   $('digital-status').textContent='Decoding '+digitalModeLabel()+' · allow several seconds for FEC synchronization';
   $('digital-input').textContent='Input: live audio (browser)';return;
  }
  const rs=await api('/api/digital/start','POST',{stream:true,mode:digitalSelectedMode(),tone_hz:digitalToneHz(),reverse:!!$('digital-qpsk-reverse')?.checked,qpsk_tracking:digitalQpskTracking(),auto_tune:!!$('digital-auto-tune')?.checked,wpm:Number($('digital-wpm').value),lo:Number($('band_low').value)||null,hi:Number($('band_high').value)||null});
  $('digital-status').textContent='Decoding '+digitalModeLabel()+' via '+(rs.decoder||'DeepCW')+'…';
  digitalReceiverTone=digitalToneHz();
  digitalFeedStarted=true;if(!preserveText){digitalCursor=0;digitalTextRaw='';digitalChannels={};renderDigitalText();}
 }catch(e){digitalFeedDetach();$('digital-status').textContent='Feed start failed: '+e.message;}
}
function digitalFeedStop(){
 digitalFeedGeneration++;
 // Invalidate any unfinished signal scan when RX is stopped.
 oliviaAcquireGeneration++;
 if(oliviaReceiver){oliviaReceiver.close();oliviaReceiver=null;}
 if(digitalFeedStarted){
  digitalFeedStarted=false;digitalFeedAgc=0;
  try{api('/api/digital/stop','POST').catch(()=>{});}catch(e){}
 }
 digitalFeedDetach();
}
async function digitalReset(clearText=false){
 if(remotePage()){
  remoteCommand({type:'digital_reset'});
  if(clearText){digitalCursor=0;digitalTextRaw='';digitalChannels={};renderDigitalText();}
  $('digital-status').textContent='Decoder reset on host.';
  return;
 }
 digitalFeedStop();
 try{await api('/api/digital/stop','POST');}catch(e){}
 if(clearText){digitalCursor=0;digitalTextRaw='';digitalChannels={};renderDigitalText();}
 if(appMode==='digital')await digitalStart(!clearText);
 // Skip anything the new decoder instance already emitted, so a preserved
 // transcript is not appended twice.
 try{const r=await api('/api/digital/text?since=0');digitalCursor=r.seq;}catch(e){}
}
const FLDIGI_MODE_MAP={CW:'cw',CWR:'cw',BPSK31:'psk31',BPSK63:'psk63',RTTY:'rtty',OLIVIA:'olivia'};
function fldigiModeToApp(name){
 const key=String(name||'').toUpperCase().replace(/[^A-Z0-9]/g,'');
 if(!key)return null;
 if(FLDIGI_MODE_MAP[key])return FLDIGI_MODE_MAP[key];
 if(key.includes('OLIVIA'))return 'olivia';
 if(key.includes('RTTY'))return 'rtty';
 if(key.includes('PSK31'))return 'psk31';
 if(key.includes('PSK63'))return 'psk63';
 if(key.startsWith('CW'))return 'cw';
 return null;
}
async function digitalPollText(){
 try{
  const r=await api('/api/digital/text?since='+digitalCursor);
  const s=await api('/api/digital/status');
  if(digitalIsMulti()){
   digitalChannels={};
   (s.channels||[]).forEach(c=>{digitalChannels[c.hz]=c.text;});
   digitalCursor=r.seq;
   renderDigitalText();
  }else if(!digitalOliviaMode()&&r.entries.length){digitalTextRaw+=r.entries.map(e=>e.text).join('');digitalCursor=r.seq;renderDigitalText();}
  digitalTxState(s.tx);
  // Backend native receiver reports spectral acquisition without enabling
  // pydigi's unsafe ongoing AFC. Never change the independent TX tone.
  const tune=s.session?.rx_tuning,readout=$('digital-rx-lock');
  if(tune&&appMode==='digital'&&digitalNativeMode()){
   const approx=Number(tune.requested_hz),hz=Number(tune.tone_hz);
   if(tune.state==='locked'&&Number.isFinite(hz)){
    const refined=digitalToneHzClamp(hz);
    if(refined!==digitalToneHz()){
     $('digital-tone').value=String(refined);
     digitalReceiverTone=refined;
     digitalToneManual=true;
     if(typeof digitalPreviewRefresh==='function')digitalPreviewRefresh();
    }
   }
   if(readout){
    const delta=Number.isFinite(approx)&&Number.isFinite(hz)?Math.round(hz-approx):0;
    readout.textContent=tune.state==='acquiring'?'Finding RX centre near '+Math.round(hz)+' Hz…':
      tune.state==='locked'?'RX locked '+Math.round(hz)+' Hz ('+(delta>=0?'+':'')+delta+' Hz correction)':
      'RX '+Math.round(hz)+' Hz · no confident spectral lock; click closer to the trace';
   }
  }
  // Decoder errors occurred in the Python worker and are not HTTP failures.
  // Surface them instead of leaving a misleading 'Decoding...' indicator.
  if(!digitalOliviaMode()&&s.session?.error) $('digital-status').textContent='RX error: '+s.session.error;
  // Follow fldigi only while a fldigi-backed mode is selected. A user who
  // picked DeepCW keeps the built-in decoder even when fldigi is open and is
  // itself sitting in CW.
  if(appMode==='digital'&&s.fldigi&&s.fldigi.available&&fldigiMode($('digital-mode').value)){
   const raw=String(s.fldigi.mode||'');
   const target=fldigiModeToApp(raw);
   if(target&&target!==$('digital-mode').value){
    $('digital-mode').value=target;digitalModeTouched=true;digitalReset(true);
   }else if(!target&&raw&&raw!==digitalLastFldigiRaw){
    $('digital-status').textContent='fldigi is in '+raw+'; the app has no matching mode.';
   }
   digitalLastFldigiRaw=raw;
  }
  if(s.ptt&&s.ptt.vfo_hz&&!digitalFreqManual)$('digital-freq').value=(s.ptt.vfo_hz/1e6).toFixed(3);
 }catch(e){}
}
function digitalTxState(tx){
 $('digital-tx').classList.toggle('active',!!tx.active);
 $('digital-tx').textContent=tx.active?('TX '+Math.round(tx.elapsed)+'s'):'TX';
 if(tx.error)$('digital-status').textContent=tx.error;
}
async function digitalSend(){
 if(digitalOliviaMode()){$('digital-status').textContent='Built-in Olivia is receive only; select external fldigi for TX.';return;}
 const text=$('digital-tx-text').value.trim();if(!text)return;
 if(remotePage()){
  // The host owns the transmitter, so the text is transmitted there.
  remoteCommand({type:'digital_send',text,mode:digitalSelectedMode(),tone_hz:digitalTxToneHz(),ptt:!!$('digital-ptt').checked});
  $('digital-tx-text').value='';
  $('digital-status').textContent='Sent to host…';
  return;
 }
 try{
  await api('/api/digital/tx','POST',{text,mode:digitalSelectedMode(),tone_hz:digitalTxToneHz(),wpm:Number($('digital-wpm').value),ptt:$('digital-ptt').checked});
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
 try{
  await api('/api/digital/log','POST',{call,freq:Number($('digital-freq').value)||14.0,mode:digitalSelectedMode().toUpperCase(),rst_sent:$('digital-rst').value||'599',rst_rcvd:$('digital-rst').value||'599'});
  $('digital-status').textContent='Logged '+call+' to RumLogNG.';
 }catch(e){$('digital-status').textContent='Log failed: '+e.message;}
}
document.addEventListener('keydown',e=>{if(appMode==='digital'&&e.key==='Escape')digitalAbort();});
