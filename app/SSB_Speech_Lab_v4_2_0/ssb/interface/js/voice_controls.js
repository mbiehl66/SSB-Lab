function voiceSetStatus(text,error=false){
 const el=$('voice-status');if(!el)return;el.textContent=text;el.classList.toggle('error',!!error);
}
async function voicePoll(){
 try{
  const s=await api('/api/voice/status');voiceState=s;
  const p=$('voice-ptt'),v=$('voice-vox');
  if(p){p.classList.toggle('active',!!s.ptt);p.disabled=!s.available;}
  if(v){v.classList.toggle('active',!!s.vox);v.disabled=!s.available;}
  voiceSetStatus(s.error?('TX: '+s.error):(s.ptt?'Transmitting':(s.vox?'VOX armed':'Ready')),!!s.error);
  const sens=$('voice-vox-sensitivity');
  if(sens&&document.activeElement!==sens){sens.value=String(Math.round(s.vox_threshold));$('voice-vox-sensitivity-out').textContent=Math.round(s.vox_threshold)+' dBFS';}
 }catch(e){voiceSetStatus('TX unavailable: '+e.message,true);}
}
/* ---- remote microphone -------------------------------------------------
   A remote page cannot reach the host's sound devices, so it captures its own
   microphone and posts float32 PCM to /api/voice/remote/feed. The host owns the
   radio output and the PTT client, so PTT/VOX always end at the same place. */
function remoteMicSupported(){return !!(navigator.mediaDevices&&navigator.mediaDevices.getUserMedia);}
async function remoteMicOpen(){
 const m=live.remoteMic;
 if(m.on)return;
 if(!remoteMicSupported())throw Error('Remote microphone unavailable: this page needs HTTPS (or localhost) microphone access');
 m.stream=await navigator.mediaDevices.getUserMedia({audio:{
  deviceId:m.deviceId?{exact:m.deviceId}:undefined,
  echoCancellation:false,noiseSuppression:false,autoGainControl:false}});
 const Ctx=window.AudioContext||window.webkitAudioContext;
 m.ctx=new Ctx({sampleRate:48000,latencyHint:'interactive'});
 if(m.ctx.sampleRate!==48000){
  const bad=m.ctx;m.ctx=null;bad.close().catch(()=>{});
  throw Error('This browser will not run at 48 kHz (got '+bad.sampleRate+' Hz)');
 }
 await m.ctx.resume().catch(()=>{});
 m.source=m.ctx.createMediaStreamSource(m.stream);
 m.gain=m.ctx.createGain();m.gain.gain.value=0;  // pulls the graph, hears nothing
 m.node=m.ctx.createScriptProcessor(4096,1,1);
 m.node.onaudioprocess=e=>{
  const d=e.inputBuffer.getChannelData(0);
  let s=0;for(let i=0;i<d.length;i++)s+=d[i]*d[i];
  m.levelDb=10*Math.log10(s/d.length+1e-12);
  if(!m.keyed||m.busySend)return;             // one request in flight, drop the rest
  const pcm=new Float32Array(d);
  m.busySend=true;
  fetch('/api/voice/remote/feed',{method:'POST',
   headers:{'Content-Type':'application/octet-stream'},body:pcm.buffer})
   .catch(()=>{}).finally(()=>{m.busySend=false;});
 };
 m.source.connect(m.node);m.node.connect(m.gain);m.gain.connect(m.ctx.destination);
 m.on=true;
 // Device labels only exist after permission, so refresh the selector once.
 if(!m.labelled){m.labelled=true;voiceDevices().catch(()=>{});}
}
async function remoteMicClose(){
 const m=live.remoteMic;
 m.on=false;m.busySend=false;m.levelDb=-120;
 try{m.stream?.getTracks().forEach(t=>t.stop());}catch(e){}
 if(m.node){m.node.onaudioprocess=null;try{m.node.disconnect();}catch(e){}}
 try{m.source?.disconnect();}catch(e){}
 try{m.gain?.disconnect();}catch(e){}
 if(m.ctx){const c=m.ctx;m.ctx=null;c.close().catch(()=>{});}
 m.stream=null;m.source=null;m.node=null;m.gain=null;
}
async function remoteMicKey(on){
 const m=live.remoteMic;
 if(on===m.keyed)return;
 try{
  await api(on?'/api/voice/remote/start':'/api/voice/remote/stop','POST',{});
  m.keyed=on;
 }catch(e){
  m.keyed=false;
  voiceSetStatus('Remote PTT failed: '+e.message,true);
 }
 voicePoll();
}
async function remoteMicStart(){
 const m=live.remoteMic;
 if(!remotePage())return;
 try{if(!m.on)await remoteMicOpen();}catch(e){voiceSetStatus(e.message,true);throw e;}
 await remoteMicKey(true);
}
async function remoteMicStop(){
 const m=live.remoteMic;
 if(!remotePage())return;
 m.voxHoldUntil=0;
 await remoteMicKey(false);
 if(!m.vox)await remoteMicClose();
}
function remoteVoxStart(){
 const m=live.remoteMic;
 if(!remoteMicSupported()){voiceSetStatus('Remote VOX unavailable: this page needs HTTPS microphone access',true);return;}
 m.vox=true;m.voxHoldUntil=0;
 remoteMicOpen().then(()=>{
  if(!m.vox)return;
  if(m.voxTimer)clearInterval(m.voxTimer);
  m.voxTimer=setInterval(remoteVoxTick,100);
  voiceSetStatus('VOX armed · remote microphone');
 }).catch(e=>{m.vox=false;voiceSetStatus('Remote VOX failed: '+e.message,true);});
}
function remoteVoxStop(){
 const m=live.remoteMic;
 m.vox=false;m.voxHoldUntil=0;
 if(m.voxTimer){clearInterval(m.voxTimer);m.voxTimer=null;}
 remoteMicKey(false).then(()=>remoteMicClose());
}
/* Remote VOX keys the host only while this browser microphone is above the
   same sensitivity threshold, with the usual 450 ms hold. */
async function remoteVoxTick(){
 const m=live.remoteMic;
 if(!m.vox||!m.on)return;
 const now=performance.now();
 const threshold=Number($('voice-vox-sensitivity')?.value||-38);
 if(Number.isFinite(m.levelDb)&&m.levelDb>=threshold)m.voxHoldUntil=now+450;
 const want=now<m.voxHoldUntil;
 if(want!==m.keyed)await remoteMicKey(want);
}
async function voiceDevices(){
 if(remotePage()){
  const sel=$('voice-input');if(!sel)return;
  if(!remoteMicSupported()){
   sel.innerHTML='';sel.add(new Option('Remote microphone unavailable (needs HTTPS)',''));
   sel.disabled=true;
   voiceSetStatus('Remote mic unavailable: open this page over HTTPS',true);
   return;
  }
  let inputs=[];
  try{inputs=(await navigator.mediaDevices.enumerateDevices()).filter(d=>d.kind==='audioinput');}catch(e){}
  let saved='';try{saved=localStorage.getItem('ssbRemoteMicId')||'';}catch(e){}
  sel.innerHTML='';
  sel.add(new Option(inputs.length?'Browser default microphone':'Microphone (allow on first PTT)',''));
  inputs.forEach((d,i)=>sel.add(new Option(d.label||('Microphone '+(i+1)),d.deviceId)));
  sel.disabled=false;
  sel.value=inputs.some(d=>d.deviceId===saved)?saved:'';
  live.remoteMic.deviceId=sel.value;
  sel.title='Microphone on this device · transmitted through the host radio';
  return;
 }
 try{
  const d=await api('/api/voice/devices'),sel=$('voice-input');if(!sel)return;
  // LAN state can arrive while this request is in flight; the host device list
  // must never replace the remote one.
  if(remotePage()){voiceDevices().catch(()=>{});return;}
  sel.innerHTML='';sel.add(new Option('Default input — '+(d.input_name||'system default'),''));
  for(const dev of d.inputs)sel.add(new Option(dev.name+' · '+dev.rate+' Hz',String(dev.id)));
  sel.value=d.input==null?'':String(d.input);
  sel.title='Microphone → '+(d.input_name||'default')+' · radio output: '+(d.output_name||'not found');
 }catch(e){voiceSetStatus('Input list failed: '+e.message,true);}
}
async function voiceInputChanged(){
 const sel=$('voice-input');if(!sel)return;
 if(remotePage()){
  // The choice belongs to this device, so it stays in local storage.
  live.remoteMic.deviceId=sel.value||'';
  try{localStorage.setItem('ssbRemoteMicId',live.remoteMic.deviceId);}catch(e){}
  if(live.remoteMic.keyed)await remoteMicKey(false);
  if(live.remoteMic.on)await remoteMicClose();
  voiceSetStatus('Remote microphone: '+(sel.selectedOptions[0]?.text||'default'));
  return;
 }
 try{await api('/api/voice/config','POST',{input_device:sel.value===''?null:Number(sel.value)});await voicePoll();}
 catch(e){voiceSetStatus('Input selection failed: '+e.message,true);}
}
function voiceSensitivity(value){
 const out=$('voice-vox-sensitivity-out');if(out)out.textContent=value+' dBFS';
 clearTimeout(voiceSensitivityTimer);
 voiceSensitivityTimer=setTimeout(()=>{api('/api/voice/config','POST',{vox_threshold:Number(value)}).catch(e=>voiceSetStatus('VOX sensitivity failed: '+e.message,true));},250);
}
let powerSaveTimer=null,tunerOn=false;
function powerChanged(value){
 const v=Math.round(Number(value)),out=$('voice-power-out');if(out)out.textContent=v+'%';
 clearTimeout(powerSaveTimer);
 powerSaveTimer=setTimeout(()=>{
  api('/api/rig/power','POST',{percent:v}).then(r=>{
   if(Number.isFinite(r.power)){$('voice-power').value=r.power;$('voice-power-out').textContent=Math.round(r.power)+'%';}
  }).catch(e=>msg('RF power failed: '+e.message,true));
 },250);
}
function swrPosition(v){
 if(!Number.isFinite(v)||v<=1)return 0;
 if(v<=2)return .4*(v-1);
 if(v<=3)return .4+.2*(v-2);
 if(v<=5)return .6+.2*(v-3)/2;
 return Math.min(1,.8+.2*Math.min(1,(v-5)/5));
}
function syncSwr(v){
 const bar=$('swr-bar'),out=$('swr-text');if(!bar)return;
 if(!Number.isFinite(v)){bar.style.width='0%';bar.dataset.level='idle';if(out)out.textContent='—';return;}
 bar.style.width=(swrPosition(v)*100).toFixed(1)+'%';
 bar.dataset.level=v>=3?'high':(v>=2?'mid':'low');
 if(out)out.textContent=v.toFixed(1);
}
function syncTunerButton(on){
 tunerOn=!!on;
 const b=$('tuner-btn');if(!b)return;
 b.classList.toggle('active',tunerOn);b.setAttribute('aria-pressed',String(tunerOn));
}
async function toggleTuner(){
 const b=$('tuner-btn');if(!b)return;
 const on=!(tunerOn||b.classList.contains('active'));
 b.disabled=true;
 try{
  const r=await api('/api/rig/tuner','POST',{on,start:on});
  syncTunerButton(!!r.on);
  setTimeout(pollRig,500);setTimeout(pollRig,1500);
 }catch(e){msg('Tuner failed: '+e.message,true);}
 finally{b.disabled=false;}
}
async function voiceSetHeld(active){
 // A remote page streams its own microphone when the browser allows capture.
 // A plain-HTTP LAN origin has no mediaDevices at all, so fall back to the
 // host microphone path: PTT must key the radio either way.
 if(remotePage()&&remoteMicSupported()){
  try{if(active)await remoteMicStart();else await remoteMicStop();}
  catch(e){voiceSetStatus(e.message,true);}
  return;
 }
 if(active===voiceLocalHeld)return;
 voiceLocalHeld=active;
 try{
  await api('/api/voice/ptt','POST',{on:active});
  await voicePoll();
  if(remotePage()&&active)
   voiceSetStatus('Transmitting through the host microphone · this page cannot capture audio without HTTPS');
 }catch(e){voiceLocalHeld=false;voiceSetStatus('PTT failed: '+e.message,true);}
}
function voiceHold(source,on){
 if(on)voiceHolds.add(source);else voiceHolds.delete(source);
 voiceSetHeld(voiceHolds.size>0);
}
function voicePttDown(event){
 event.preventDefault();
 try{event.currentTarget.setPointerCapture(event.pointerId);}catch(e){}
 voiceHold('pointer:'+event.pointerId,true);
}
function voicePttUp(event){
 const source='pointer:'+event.pointerId;
 voiceHold(source,false);
 try{event.currentTarget.releasePointerCapture(event.pointerId);}catch(e){}
}
function voiceTypingTarget(target){
 return target && (target.closest?.('input,textarea,select,[contenteditable="true"]')||false);
}
window.addEventListener('keydown',event=>{
 if(event.code!=='Space'||event.repeat||voiceTypingTarget(event.target))return;
 event.preventDefault();
 voiceHold('space',true);
});
window.addEventListener('keyup',event=>{
 if(event.code==='Space')voiceHold('space',false);
});
window.addEventListener('pointerup',event=>{voiceHold('pointer:'+event.pointerId,false);});
window.addEventListener('pointercancel',event=>{voiceHold('pointer:'+event.pointerId,false);});
async function voiceVoxToggle(){
 if(remotePage()&&remoteMicSupported()){
  if(live.remoteMic.vox)remoteVoxStop();else remoteVoxStart();
  return;
 }
 try{await api('/api/voice/vox','POST',{on:!voiceState.vox});await voicePoll();}
 catch(e){voiceSetStatus('VOX failed: '+e.message,true);}
}
function voiceRelease(){
 voiceHolds.clear();
 voiceSetHeld(false);
}
window.addEventListener('blur',voiceRelease);
/* Release this browser's microphone and unkey the host before the page goes
   away; a closed tab must never leave the transmitter keyed. */
function remoteMicUnload(){
 const m=live.remoteMic;
 if(m.voxTimer){clearInterval(m.voxTimer);m.voxTimer=null;}
 m.vox=false;
 if(!m.on&&!m.keyed)return;
 m.on=false;m.keyed=false;m.busySend=false;
 try{m.stream?.getTracks().forEach(t=>t.stop());}catch(e){}
 try{navigator.sendBeacon('/api/voice/remote/stop',new Blob(['{}'],{type:'application/json'}));}catch(e){}
}
window.addEventListener('beforeunload',()=>{remoteMicUnload();try{navigator.sendBeacon('/api/voice/stop',new Blob(['{}'],{type:'application/json'}));}catch(e){}});
let appLastActive=true,appHeartbeatTimer=null;
function appInactive(){
 voiceRelease();
 api('/api/voice/stop','POST',{}).catch(()=>{});
}
async function appHeartbeat(){
 const visible=document.visibilityState==='visible';
 const focused=document.hasFocus();
 const active=visible&&focused;
 try{await api('/api/app/heartbeat','POST',{active,visible,focused});}catch(e){}
 if(!active&&appLastActive)appInactive();
 appLastActive=active;
}
async function syncAutoOff(){
 const el=$('auto-off-min');if(!el)return;
 const box=el.closest('.auto-off');if(box)box.hidden=!isLocalHost();
 if(!isLocalHost())return;
 try{const r=await api('/api/app/timeout');if(Number.isFinite(r.minutes))el.value=r.minutes;}catch(e){}
}
async function saveAutoOff(){
 const el=$('auto-off-min');if(!el)return;
 const minutes=Math.round(Number(el.value));
 if(!(minutes>=1&&minutes<=1440)){msg('Auto-off must be between 1 and 1440 minutes.',true);return;}
 try{
  const r=await api('/api/app/timeout','POST',{minutes});
  el.value=r.minutes;msg('Auto-off set to '+r.minutes+' minutes without an active window.');
 }catch(e){msg('Auto-off not set: '+e.message,true);}
}
appHeartbeatTimer=setInterval(appHeartbeat,5000);appHeartbeat();
document.addEventListener('visibilitychange',appHeartbeat);
window.addEventListener('focus',appHeartbeat);
window.addEventListener('blur',appHeartbeat);
window.addEventListener('pagehide',()=>{remoteMicUnload();try{navigator.sendBeacon('/api/voice/stop',new Blob(['{}'],{type:'application/json'}));}catch(e){}});
let digitalPttOn=false,digitalPttTimer=null;
