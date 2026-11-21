/* Digital-mode UI subsystem. Adds to the base app. */
function renderDigitalText(){
 const safe=digitalTextRaw.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
 const html=safe.replace(CALL_RE,m=>'<mark class="call">'+m+'</mark>');
 const el=$('digital-text');if(!el)return;el.innerHTML=html;el.scrollTop=el.scrollHeight;
}
let digitalPskMod='bpsk',digitalPskRate=31;
function digitalSelectedMode(){
 const base=$('digital-mode').value;
 return base==='psk'?(digitalPskMod==='qpsk'?'qpsk':'psk')+String(digitalPskRate):base;
}
function digitalPskRefresh(){
 const isPsk=$('digital-mode').value==='psk';
 $('digital-psk-options').hidden=!isPsk;
 $('digital-qpsk-polarity').hidden=!(isPsk&&digitalPskMod==='qpsk');
 for(const choice of ['bpsk','qpsk']){
  const button=$('digital-psk-'+choice),pressed=digitalPskMod===choice;
  button.classList.toggle('active',pressed);
  button.setAttribute('aria-pressed',String(pressed));
 }
 for(const rate of [31,63]){
  const button=$('digital-psk-'+rate),pressed=digitalPskRate===rate;
  button.classList.toggle('active',pressed);
  button.setAttribute('aria-pressed',String(pressed));
 }
}
function digitalModeChanged(){
 digitalModeTouched=true;
 if(['psk','rtty'].includes($('digital-mode').value)&&!digitalToneManual)$('digital-tone').value=1000;
 digitalPskRefresh();drawSpectrum();
 if(appMode==='digital')digitalReset();
}
function digitalPskChoose(which,value){
 if(which==='mod')digitalPskMod=value;
 if(which==='rate')digitalPskRate=Number(value);
 digitalPskRefresh();
 if(appMode==='digital')digitalReset();
}
// Digital tuning uses the EXISTING band-scope spectrum; no duplicate waterfall.
// The RF dial field (digital-freq, MHz) is deliberately separate.
let digitalReceiverTone=null, digitalPreserveTextOnRestart=false;
function digitalTunable(){
 return appMode==='digital' && ['psk','rtty'].includes($('digital-mode').value);
}
function digitalTuneCentreHz(hz){
 const n=Number(hz);
 if(!Number.isFinite(n))return null;
 return Math.max(200,Math.min(3200,Math.round(n)));
}
function digitalToneEditing(){
 digitalToneManual=true;
 drawSpectrum(); // Preview without resetting on every keystroke.
}
async function digitalToneCommit(){
 if(!digitalTunable())return;
 const hz=digitalTuneCentreHz($('digital-tone').value);
 if(hz===null)return;
 $('digital-tone').value=String(hz);
 digitalToneManual=true;
 drawSpectrum();
 if(hz!==digitalReceiverTone){
  digitalReceiverTone=hz;
  await digitalReset(true); // Restart continuous PSK/RTTY carrier history.
  $('digital-status').textContent='Tuned '+digitalSelectedMode().toUpperCase()+' centre to '+hz+' Hz';
 }
}
function digitalSpectrumMarker(c,x,top,bottom){
 if(!digitalTunable())return;
 const hz=digitalTuneCentreHz($('digital-tone').value);
 if(hz===null)return;
 const rtty=$('digital-mode').value==='rtty';
 c.save();c.font='bold 14px sans-serif';c.textAlign='center';c.lineWidth=2;
 function line(freq,color,label,dy){
  if(freq<0||freq>4000)return;
  const xx=x(freq);
  c.strokeStyle=color;c.beginPath();c.moveTo(xx,top);c.lineTo(xx,bottom);c.stroke();
  if(label){
   const labelWidth=c.measureText(label).width+12;
   const labelCentre=Math.max(58+labelWidth/2,Math.min(xx,745-labelWidth/2));
   c.fillStyle='rgba(7,18,26,.9)';
   c.fillRect(labelCentre-labelWidth/2,top+dy,labelWidth,21);
   c.fillStyle=color;c.fillText(label,labelCentre,top+dy+15);
  }
 }
 if(rtty){
  line(hz-85,'#ffd166','Mark',1);
  line(hz+85,'#90e2fa','Space',27);
  c.setLineDash([4,5]);line(hz,'#e7eff6','',0);c.setLineDash([]);
 }else{line(hz,'#ffd166',String(hz)+' Hz',1);}
 c.restore();
}
function digitalSpectrumPointer(e){
 if(!digitalTunable()||e.button!==0)return;
 const canvas=$('spectrum'),rect=canvas.getBoundingClientRect();
 const plotX=(e.clientX-rect.left)*canvas.width/rect.width;
 const plotY=(e.clientY-rect.top)*canvas.height/rect.height;
 const left=58,right=canvas.width-15,top=14,bottom=canvas.height-31;
 if(plotX<left||plotX>right||plotY<top||plotY>bottom)return;
 e.preventDefault();
 const preview=evt=>{
  const xx=(evt.clientX-rect.left)*canvas.width/rect.width;
  const hz=digitalTuneCentreHz(4000*Math.max(0,Math.min(1,(xx-left)/(right-left))));
  if(hz!==null){$('digital-tone').value=String(hz);digitalToneEditing();}
 };
 preview(e);canvas.setPointerCapture(e.pointerId);
 const move=evt=>preview(evt);
 const finish=evt=>{
  if(evt.type!=='pointercancel')preview(evt);
  canvas.removeEventListener('pointermove',move);
  canvas.removeEventListener('pointerup',finish);
  canvas.removeEventListener('pointercancel',finish);
  try{canvas.releasePointerCapture(e.pointerId);}catch(_){}
  if(evt.type==='pointercancel'){
   if(digitalReceiverTone!==null)$('digital-tone').value=String(digitalReceiverTone);
   drawSpectrum();
  }else{digitalToneCommit().catch(err=>{$('digital-status').textContent='Tune failed: '+err.message;});}
 };
 canvas.addEventListener('pointermove',move);
 canvas.addEventListener('pointerup',finish);
 canvas.addEventListener('pointercancel',finish);
}

let digitalWpmTimer=null;
function digitalWpmHint(v){clearTimeout(digitalWpmTimer);digitalWpmTimer=setTimeout(()=>{api('/api/digital/wpm','POST',{wpm:Number(v)}).catch(()=>{});},350);}
function digitalWpmAuto(){digitalWpmManual=false;api('/api/digital/wpm','POST',{wpm:0}).catch(()=>{});}
async function digitalTune(){
 $('digital-status').textContent='Scanning 200-3200 Hz for a keyed note…';
 try{
  const r=await api('/api/digital/tune','POST',{seconds:3,file:currentFileName||null,device:currentFileName?null:($('usb-monitor-device')?.value||localStorage.getItem('ssbLastInputDevice')||null),lo:Number($('band_low').value)||null,hi:Number($('band_high').value)||null});
  $('digital-tone').value=r.tone_hz;
  if(!(Number($('band_low').value)<=r.tone_hz&&r.tone_hz<=Number($('band_high').value))){
   $('band_low').value=Math.max(80,r.tone_hz-250);
   $('band_high').value=Math.min(3800,r.tone_hz+250);
   updateControl($('band_low'));updateControl($('band_high'));drawSpectrum();
  }
  $('digital-status').textContent='CW note '+r.tone_hz+' Hz · '+r.median_mark_ms+' ms marks · contrast '+r.contrast+':1';
 }catch(e){$('digital-status').textContent='Tune failed: '+e.message;}
}
function shiftBand(d){
 const lo=$('band_low'),hi=$('band_high');
 let a=Number(lo.value)+d,b=Number(hi.value)+d;
 if(a<80){b+=80-a;a=80;}
 if(b>3800){a-=b-3800;b=3800;}
 lo.value=Math.max(80,Math.round(a));hi.value=Math.min(3800,Math.round(b));
 updateControl(lo);updateControl(hi);drawSpectrum();
 if(appMode==='digital'&&$('digital-mode').value==='cw'&&(Number(hi.value)-Number(lo.value))<=1000)$('digital-tone').value=Math.round((Number(lo.value)+Number(hi.value))/2);
}
async function setAppMode(mode){
 if(mode===appMode)return;
 appMode=mode;const digital=mode==='digital';
 document.body.classList.toggle('digital-mode',digital);
 $('mode-ssb').classList.toggle('active',!digital);
 $('mode-digital').classList.toggle('active',digital);
 $('digital-panel').hidden=!digital;
 $('band-presets-ssb').classList.toggle('hidden',digital);
 $('band-presets-digital').classList.toggle('hidden',!digital);
 if(digital){
  savedNotch=$('enable_notch').checked;savedSolar=$('solar_comb').checked;
  if($('enable_notch').checked){$('enable_notch').checked=false;toggleStage($('enable_notch'));}
  if($('solar_comb').checked){$('solar_comb').checked=false;solarCombChanged();}
  try{await digitalLoad();}catch(e){$('digital-status').textContent='Digital setup failed: '+e.message;}
  try{await usbDevices();}catch(e){}
  if(!digitalPoll)digitalPoll=setInterval(digitalPollText,400);
  if(digitalFeedStreamWanted())await digitalFeedStart();else await digitalStart();
 }else{
  await digitalStop();
  if(digitalPoll){clearInterval(digitalPoll);digitalPoll=null;}
  if(savedNotch&&!$('enable_notch').checked){$('enable_notch').checked=true;toggleStage($('enable_notch'));}
  if(savedSolar&&!$('solar_comb').checked){$('solar_comb').checked=true;solarCombChanged();}
 }
}
function setBandEdges(a,b){
 a=Math.max(80,Math.min(3600,Math.round(a)));b=Math.max(a+10,Math.min(3800,Math.round(b)));
 $('band_low').value=a;$('band_high').value=b;
 updateControl($('band_low'));updateControl($('band_high'));syncBandCentre();drawSpectrum();
}
function setDigitalBand(w){
 const tone=Number($('digital-tone')?.value)||700;
 const cur=(Number($('band_low').value)+Number($('band_high').value))/2;
 const c=Number.isFinite(cur)&&cur>0?cur:tone;
 const [a,b]=bandAround(c,w);
 $('band_low').value=a;$('band_high').value=b;
 updateControl($('band_low'));updateControl($('band_high'));syncBandCentre();drawSpectrum();
}
async function digitalLoad(){
 const s=await api('/api/digital/status');
 const chosen=$('digital-mode').value;
 $('digital-mode').innerHTML=s.modes.map(m=>`<option value="${m.id}">${m.label} — ${m.decoder}</option>`).join('');
 // Rebuilding options must not silently switch the active PSK/RTTY/CW mode.
 $('digital-mode').value=(digitalModeTouched&&s.modes.some(m=>m.id===chosen))?chosen:'cw_builtin';
 digitalPskRefresh();
 $('digital-tools').textContent='fldigi '+(s.tools.fldigi?(s.fldigi&&s.fldigi.available?'running':'installed, not running'):'missing')+' · multimon-ng '+(s.tools.multimon_ng?'installed':'missing')+' · JS8Call '+(s.tools.js8call?'installed':'missing')+' · WSJT-X '+(s.tools.wsjtx?'installed':'missing')+' · flrig '+(s.ptt.available?'connected':'installed, not running');
 const btns=[];
 if(!s.tools.js8call)btns.push('<button type="button" onclick="installTool(\'js8call\')">Install JS8Call</button>');
 $('digital-launch').innerHTML=btns.join(' ');
 digitalTxState(s.tx);
}
async function digitalStart(){
 // RTTY's standard 170-Hz shift uses a 1000-Hz centre (mark 915, space 1085).
 // Preserve an explicit user-selected centre to support different tuning.
 if($('digital-mode').value==='rtty'&&!digitalToneManual)$('digital-tone').value=1000;
 if($('digital-mode').value==='cw'){
  $('digital-status').textContent='Starting fldigi…';
  try{await api('/api/digital/stop','POST');}catch(e){}
 }
 if(digitalFeedStreamWanted()){await digitalFeedStart();return;}
 if(live.playing&&$('digital-mode').value!=='cw_multi'){
  digitalCursor=0;if(!digitalPreserveTextOnRestart)digitalTextRaw='';renderDigitalText();
  $('digital-status').textContent='Stop the live monitor first: the browser holds the audio device.';
  $('digital-input').textContent='Input: live audio (browser)';
  return;
 }
 try{
  const r0=await api('/api/digital/start','POST',{file:currentFileName||null,device:currentFileName?null:($('usb-monitor-device')?.value||null),mode:digitalSelectedMode(),reverse:$('digital-qpsk-reverse').checked,tone_hz:Number($('digital-tone').value),wpm:Number($('digital-wpm').value),lo:Number($('band_low').value)||null,hi:Number($('band_high').value)||null});
  $('digital-status').textContent='Decoding '+digitalSelectedMode().toUpperCase()+' via '+(r0.decoder||'built-in CW')+'…';
  digitalReceiverTone=Number($('digital-tone').value);
  digitalLoad().catch(()=>{});
  $('digital-input').textContent='Input: '+(currentFileName?currentFileName+' (file)':(($('usb-monitor-device').selectedOptions[0]?.text)||'system default'));
  digitalCursor=0;if(!digitalPreserveTextOnRestart)digitalTextRaw='';renderDigitalText();
 }catch(e){$('digital-status').textContent='Start failed: '+e.message;}
}
async function digitalStop(){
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
function digitalFeedStreamWanted(){
 return appMode==='digital'&&live.playing&&$('digital-mode').value!=='cw'&&!!live.procAnalyser&&!!live.silent;
}
// HTTP requests can complete out of order. PSK31/RTTY timing state must
// consume samples sequentially; serialize the local digital-mode feed.
let pskFeedTail=Promise.resolve(), pskFeedPending=0, pskFeedGeneration=0;
function digitalFeedAttach(){
 if(live.feedNode||!digitalFeedStreamWanted())return;
 live.feedNode=live.ctx.createScriptProcessor(8192,1,1);
 live.feedNode.onaudioprocess=e=>{
  if(!digitalFeedStarted||appMode!=='digital')return;
  const d=e.inputBuffer.getChannelData(0);
  const packet=new Blob([new Float32Array(d).buffer]);
  if(!['psk','rtty'].includes($('digital-mode').value)){
   api('/api/digital/feed','POST',packet).catch(()=>{});
   return;
  }
  if(pskFeedPending>=4){
   // Deliberately conspicuous: a gap invalidates PSK phase/timing continuity.
   $('digital-status').textContent='Digital audio feed overloaded: a block was dropped. Restart decoding for a clean sync.';
   return;
  }
  const generation=pskFeedGeneration;
  pskFeedPending++;
  pskFeedTail=pskFeedTail.catch(()=>{}).then(()=>{
   if(!digitalFeedStarted||generation!==pskFeedGeneration)return;
   return api('/api/digital/feed','POST',packet);
  }).catch(()=>{
   $('digital-status').textContent='Digital audio feed error: received text may be incomplete; restart decoding.';
  }).finally(()=>{pskFeedPending--;});
 };
 live.procAnalyser.connect(live.feedNode);
 live.feedNode.connect(live.silent);
}
function digitalFeedDetach(){
 if(!live.feedNode)return;
 try{live.procAnalyser.disconnect(live.feedNode);}catch(e){}
 try{live.feedNode.disconnect();}catch(e){}
 live.feedNode.onaudioprocess=null;live.feedNode=null;
}
async function digitalFeedStart(){
 if($('digital-mode').value==='rtty'&&!digitalToneManual)$('digital-tone').value=1000;
 if(digitalFeedStarted)return;
 if(!digitalFeedStreamWanted())return;
 digitalFeedAttach();
 // CW-only auto-note detection; PSK31 uses the selected continuous carrier.
 if(currentFileName&&!digitalToneManual&&$('digital-mode').value.startsWith('cw'))await digitalTune();
 try{
  await api('/api/digital/stop','POST').catch(()=>{});
  const rs=await api('/api/digital/start','POST',{stream:true,mode:digitalSelectedMode(),reverse:$('digital-qpsk-reverse').checked,tone_hz:Number($('digital-tone').value),wpm:Number($('digital-wpm').value)});
  $('digital-status').textContent='Decoding '+digitalSelectedMode().toUpperCase()+' via '+(rs.decoder||'built-in CW')+'…';
  digitalReceiverTone=Number($('digital-tone').value);
  digitalFeedStarted=true;digitalCursor=0;if(!digitalPreserveTextOnRestart)digitalTextRaw='';renderDigitalText();
 }catch(e){digitalFeedDetach();$('digital-status').textContent='Feed start failed: '+e.message;}
}
function digitalFeedStop(){
 // Cancel still-queued PSK chunks when a new DigitalSession starts.
 pskFeedGeneration++;
 if(digitalFeedStarted){
  digitalFeedStarted=false;digitalFeedAgc=0;
  try{api('/api/digital/stop','POST').catch(()=>{});}catch(e){}
 }
 digitalFeedDetach();
}
async function digitalReset(preserveText=false){
 digitalFeedStop();
 try{await api('/api/digital/stop','POST');}catch(e){}
 digitalPreserveTextOnRestart=!!preserveText;
 digitalCursor=0;
 if(!preserveText){digitalTextRaw='';renderDigitalText();}
 try{
  if(appMode==='digital')await digitalStart();
 }finally{digitalPreserveTextOnRestart=false;}
}
const FLDIGI_MODE_MAP={CW:'cw',BPSK31:'psk',BPSK63:'psk',QPSK31:'psk',QPSK63:'psk',RTTY:'rtty',OLIVIA:'olivia'};
function fldigiModeToApp(name){
 const key=String(name||'').toUpperCase().replace(/[^A-Z0-9]/g,'');
 if(FLDIGI_MODE_MAP[key])return FLDIGI_MODE_MAP[key];
 if(key.startsWith('BPSK')||key.startsWith('QPSK'))return 'psk';
 if(key.startsWith('RTTY'))return 'rtty';
 if(key.startsWith('OLIVIA'))return 'olivia';
 if(key==='CW')return 'cw';
 return null;
}
async function digitalPollText(){
 try{
  const r=await api('/api/digital/text?since='+digitalCursor);
  if(r.entries.length){digitalTextRaw+=r.entries.map(e=>e.text).join('');digitalCursor=r.seq;renderDigitalText();}
  const s=await api('/api/digital/status');
  digitalTxState(s.tx);
  if(s.session?.error){
   $('digital-status').textContent=s.session.error;
  }
  // Do not let a separately-running fldigi instance hijack the local PSK decoder.
  if(appMode==='digital'&&s.fldigi&&s.fldigi.available&&
     !(s.session?.status==='running'&&['rtty','psk31','psk63','qpsk31','qpsk63'].includes(s.session?.mode))){
   const target=fldigiModeToApp(s.fldigi.mode);
   if(target&&target!==$('digital-mode').value){
    $('digital-mode').value=target;digitalModeTouched=true;digitalReset();
   }
  }
  if(s.ptt&&s.ptt.vfo_hz&&!digitalFreqManual)$('digital-freq').value=(s.ptt.vfo_hz/1e6).toFixed(3);
  if(s.session&&s.session.wpm>0){
   const w=Math.round(s.session.wpm);
   if(!digitalWpmManual)$('digital-wpm').value=w;
   $('digital-wpm-auto').textContent='Auto '+w;
  }
 }catch(e){}
}
function digitalTxState(tx){
 $('digital-tx').classList.toggle('active',!!tx.active);
 $('digital-tx').textContent=tx.active?('TX '+Math.round(tx.elapsed)+'s'):'TX';
 if(tx.error)$('digital-status').textContent=tx.error;
}
async function digitalSend(){
 const text=$('digital-tx-text').value.trim();if(!text)return;
 try{
  // The backend routes keyed TX to the radio's USB audio interface.
  // No separate output-device selection is needed.
  await api('/api/digital/tx','POST',{text,mode:digitalSelectedMode(),
   wpm:Number($('digital-wpm').value),
   tone_hz:Number($('digital-tone').value),
   ptt:$('digital-ptt').checked});
  digitalTextRaw+='\nTX ▸ '+text+'\n';
  renderDigitalText();
  $('digital-tx-text').value='';
  $('digital-status').textContent='Transmitting…';
 }catch(e){$('digital-status').textContent='TX failed: '+e.message;}
}
async function digitalAbort(){try{await api('/api/digital/tx/stop','POST',{});}catch(e){}}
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
