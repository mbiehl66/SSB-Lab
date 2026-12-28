/* The chain the operator last left in place, so a reload restarts the live
   input with those settings instead of factory defaults. */
const SESSION_STATE_KEY='ssb_session_state_v1';
let sessionSaveTimer=null;
function snapshotSession(){
 try{localStorage.setItem(SESSION_STATE_KEY,JSON.stringify({rxGainVersion:1,order:chainOrder(),options:options()}));}catch(e){}
 flushRadioBandMemoryFrequency();rememberRadioBandSettings();
}
function scheduleSessionSave(){
 if(sessionSaveTimer)return;
 sessionSaveTimer=setTimeout(()=>{sessionSaveTimer=null;snapshotSession();},400);
}
document.addEventListener('input',scheduleSessionSave,true);
document.addEventListener('change',scheduleSessionSave,true);
window.addEventListener('pagehide',snapshotSession);
let currentFileName='', currentLiveLabel='';
function sourceLabel(text){const el=$('source-label');el.textContent=text;el.title=text;}
function inputDeviceLabel(name){const n=name||'System default';const kind=/\busb\b|codec|pnp/i.test(n)?'USB':/\bline[ -]?in\b|line input/i.test(n)?'Line in':/microphone|mic\b/i.test(n)?'Microphone':'Live input';return kind+' · '+n;}
function tab(which){
 if(remotePage()){
  $('pane-file').classList.toggle('hidden',which!=='file');$('pane-usb').classList.toggle('hidden',which!=='usb');
  $('tabfile').checked=which==='file';$('tabusb').checked=which==='usb';
  remoteCommand({type:'source',value:which});
  return;
 }
 $('pane-file').classList.toggle('hidden',which!=='file');$('pane-usb').classList.toggle('hidden',which!=='usb');$('tabfile').checked=which==='file';$('tabusb').checked=which==='usb';$('live-play').disabled=false;
 try{localStorage.setItem('ssbLastSource',which);}catch(e){}
 $('live-record').hidden=false;
 if(which!=='file'&&live.fileRec)stopFileRecord(true);
 if(which==='usb'){
  sourceLabel(currentLiveLabel||inputDeviceLabel($('usb-monitor-device').selectedOptions?.[0]?.text));
  usbDevices();
  if(!(live.playing&&live.sourceMode==='usb'))usbStart().catch(e=>msg('Live input failed: '+e.message,true));
 } else sourceLabel(currentFileName||'No audio file');
}
window.addEventListener('error',e=>{try{fetch('/api/client-error',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:String(e.message),src:String(e.filename||''),line:e.lineno||0,stack:String(e.error&&e.error.stack||'').slice(0,800)})}).catch(()=>{});}catch(_){}});
window.addEventListener('unhandledrejection',e=>{try{fetch('/api/client-error',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:'unhandled: '+String(e.reason&&e.reason.message||e.reason),src:'promise',line:0,stack:String(e.reason&&e.reason.stack||'').slice(0,800)})}).catch(()=>{});}catch(_){}});
let msgTimer=null;
function msg(m, err=false){$('message').classList.remove('hidden');$('message').textContent=m;$('message').classList.toggle('error',err);clearTimeout(msgTimer);msgTimer=setTimeout(()=>{$('message').classList.add('hidden');},10000);}
async function api(path, method='GET', body=null){
 let r;
 try{r=await fetch(path,{method,headers:body&&!(body instanceof Blob)?{'Content-Type':'application/json'}:{},body:body instanceof Blob?body:body?JSON.stringify(body):undefined});}
 catch(err){throw Error('Lost connection to the local app. Check that its Terminal window remains open. '+err.message);}
 let x;
 try{x=await r.json();}catch(err){throw Error('Unexpected response from the local app (HTTP '+r.status+').');}
 if(!r.ok)throw Error(x.error||'Request failed');return x;
}
async function upload(){
 let f=$('source').files[0];
 if(!f){msg('Select a file first.',true);return;}
 if(f.size>350000000){msg('File must be smaller than 350 MB.',true);return;}
 if(!/\.(mp3|wav|flac|ogg|aiff|aif|m4a|mp4|m4v|aac|opus|wma)$/i.test(f.name)){
   msg('Unsupported format. Use MP3, WAV, FLAC, OGG, AIFF, M4A, AAC, Opus, or WMA.',true);return;
 }
 if(typeof liveClose==='function')liveClose();
 spectrumData=null;liveSpectrum=null;liveProcessedSpectrum=null;autoNotches=[];drawSpectrum();
 $('source').disabled=true;
 msg('Importing and decoding '+f.name+' …');
 try{
   let r=await api('/api/upload?name='+encodeURIComponent(f.name),'POST',f);
   currentFileName=r.source_name||f.name;sourceLabel(currentFileName);
   live.fileDuration=Number(r.duration)||0;live.pendingSeekRatio=0;$('live-seek').disabled=!live.fileDuration;$('live-seek').value=0;$('live-clock').textContent='00:00 / '+fmtTime(live.fileDuration);$('file-position-row').hidden=false;
   $('message').classList.add('hidden'); // Source name is already displayed above.
   updateSpectrum();
   if(appMode==='digital')await digitalReset(true);
 }catch(e){msg('Import failed: '+e.message,true);}
 finally{$('source').disabled=false;}
}
async function devices(){try{let d=await api('/api/devices');$('device').innerHTML='';for(let dev of d.devices){let o=new Option(dev.name+' · '+dev.rate+' Hz',String(dev.id));$('device').add(o);}let target=d.devices.find(x=>/USB Audio CODEC|IC-7300|USB PnP/i.test(x.name));if(target)$('device').value=String(target.id);if(!d.devices.length)msg('No audio input devices found.',true);}catch(e){msg('Audio-device scan failed: '+e.message,true)}}
async function recordStart(){
 try{
  let dev=$('device').value;if(!/^\d+$/.test(dev)){await devices();dev=$('device').value;}
  if(!/^\d+$/.test(dev))throw Error('No capture device selected. Scan devices and choose the radio input.');
  let r=await api('/api/record/start','POST',{device:Number(dev)});msg('Recording to '+r.file);
 }catch(e){msg(e.message,true)}
}
async function recordStop(){if(!(live.playing&&live.sourceMode==='usb')&&typeof liveClose==='function')liveClose();try{let r=await api('/api/record/stop','POST',{});currentFileName=r.file;msg(r.dropped_frames?'Saved, but audio frames were dropped: '+r.dropped_frames:'Recording saved · '+(r.input_type||'AF')+(r.input_type==='IF'?' → demodulated':'')+'.');updateSpectrum();}catch(e){msg(e.message,true)}}
function encodeWav(samples,rate){
 const buffer=new ArrayBuffer(44+samples.length*2),v=new DataView(buffer);
 const text=(o,s)=>{for(let i=0;i<s.length;i++)v.setUint8(o+i,s.charCodeAt(i));};
 text(0,'RIFF');v.setUint32(4,36+samples.length*2,true);text(8,'WAVE');text(12,'fmt ');
 v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,rate,true);
 v.setUint32(28,rate*2,true);v.setUint16(32,2,true);v.setUint16(34,16,true);text(36,'data');
 v.setUint32(40,samples.length*2,true);
 let o=44;for(let i=0;i<samples.length;i++){const x=Math.max(-1,Math.min(1,samples[i]));v.setInt16(o,x<0?x*0x8000:x*0x7fff,true);o+=2;}
 return buffer;
}
function stopFileRecord(download=true){
 const rec=live.fileRec;if(!rec)return null;
 live.fileRec=null;
 try{live.matchLimiter.disconnect(rec.node);}catch(e){}
 try{rec.node.disconnect();}catch(e){}
 const b=$('live-record');if(b){b.dataset.recording='0';b.textContent='● Record';}
 if(!download)return null;
 const total=rec.chunks.reduce((n,c)=>n+c.length,0),samples=new Float32Array(total);
 let at=0;for(const c of rec.chunks){samples.set(c,at);at+=c.length;}
 const blob=new Blob([encodeWav(samples,rec.rate)],{type:'audio/wav'});
 const name='SSB_Speech_Lab_processed_'+new Date().toISOString().replace(/[:.]/g,'-')+'.wav';
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;
 document.body.appendChild(a);a.click();a.remove();
 setTimeout(()=>URL.revokeObjectURL(a.href),2000);
 msg('Processed audio downloaded as '+name);
 return name;
}
function toggleFileRecord(){
 const b=$('live-record');
 if(live.fileRec){stopFileRecord(true);return;}
 if(!live.playing||live.sourceMode!=='file'||!live.ctx||!live.matchLimiter||!live.silent){msg('Load and play an audio file first.',true);return;}
 const node=live.ctx.createScriptProcessor(4096,1,1);
 const rec={node,chunks:[],rate:live.ctx.sampleRate};
 node.onaudioprocess=e=>{if(live.fileRec===rec)rec.chunks.push(new Float32Array(e.inputBuffer.getChannelData(0)));};
 live.matchLimiter.connect(node);node.connect(live.silent);
 live.fileRec=rec;
 b.dataset.recording='1';b.textContent='■ Stop record';
 msg('Recording processed file playback…');
}
function options(){let x={};for(let k of Object.keys(defs))x[k]=Number($(k).value);x.cf_spectral_level=Number($('cf-spectral-level').value);x.nr_method='spectral';x.chain_order=chainOrder();x.chain_enabled=chainEnabled();x.chain_strength=chainStrength();x.adaptive_wide_noise=$('adaptive_wide_noise').checked;x.enable_gate=$('enable_gate').checked;x.ai=false;x.ai_alc=false;x.level_match=$('level_match').checked;x.suppression_level=suppressionLevel||3;
for(const id of [...stages,'enable_bandpass'])x[id]=$(id).checked;x.notch_manual=$('notch_manual').checked;x.band_order=Number($('band_order').value);x.adjacent_enable=$('adjacent_enable').checked;x.fft=4096;x.max_notches=8;return x;}
function selectedDpdfModel(){
 const select=$('dpdf-model');let value='dpdfnet2';
 try{const saved=localStorage.getItem('ssbDpdfModel');if(['dpdfnet2','dpdfnet8'].includes(saved))value=saved;}catch(e){}
 if(select)select.value=value;return value;
}
async function changeDpdfModel(){
 const value=$('dpdf-model').value;
 try{localStorage.setItem('ssbDpdfModel',value);}catch(e){}
 if(live.playing&&$('live-engine').value==='dpdfnet')await neuralEngineChanged();
}
async function checkNeural(){
 selectedDpdfModel();
 try{
  streamInfo=await api('/api/neural/status');
  for(const option of $('dpdf-model').options){const status=streamInfo.dpdf_models?.[option.value];option.disabled=!!status&&!status.available;}
  const engines=streamInfo.engines;
  $('neural-health').textContent='DPDFNet: '+(engines.dpdfnet?.installed?'installed':'not installed');
  for(const option of $('live-engine').options){
   if(option.value!=='conventional')option.disabled=!engines[option.value]?.installed;
  }
  refreshProcessingPanels();
 }catch(e){$('neural-health').textContent='Model check failed: '+e.message;}
}
