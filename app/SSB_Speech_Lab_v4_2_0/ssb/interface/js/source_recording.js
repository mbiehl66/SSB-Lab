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
function options(){let x={};for(let k of Object.keys(defs))x[k]=Number($(k).value);x.nr_method='spectral';x.chain_order=chainOrder();x.chain_enabled=chainEnabled();x.chain_strength=chainStrength();x.adaptive_wide_noise=$('adaptive_wide_noise').checked;x.enable_gate=$('enable_gate').checked;x.ai=false;x.ai_alc=false;x.level_match=$('level_match').checked;x.suppression_level=suppressionLevel||4;
for(const id of [...stages,'enable_bandpass'])x[id]=$(id).checked;x.notch_manual=$('notch_manual').checked;x.band_order=Number($('band_order').value);x.adjacent_enable=$('adjacent_enable').checked;x.fft=4096;x.max_notches=8;return x;}
async function checkNeural(){
 try{
  streamInfo=await api('/api/neural/status');
  const engines=streamInfo.engines;
  $('neural-health').textContent='DPDFNet: '+(engines.dpdfnet?.installed?'installed':'not installed');
  for(const option of $('live-engine').options){
   if(option.value!=='conventional')option.disabled=!engines[option.value]?.installed;
  }
  refreshProcessingPanels();
 }catch(e){$('neural-health').textContent='Model check failed: '+e.message;}
}
function setLevelBar(id,db){
 const bar=$(id);if(!bar)return;
 if(!Number.isFinite(db)){bar.style.width='0%';bar.dataset.level='idle';return;}
 const pct=Math.max(0,Math.min(100,(Number(db)+60)/60*100));
 bar.style.width=pct.toFixed(1)+'%';
 bar.dataset.level=db>=-3?'clip':(db>=-18?'hot':(db>=-45?'normal':'weak'));
}
function outputBoostBase(){
 // Do not add fixed 1.5–2x makeup on the live IC-7300 receive path: the
 // shared speech/RMS/LUFS chain already controls loudness. This otherwise
 // drives the final compressor into sustained gain reduction on strong signals.
 // File playback retains the previous output-level behavior.
 // LUFS control is the FINAL makeup authority. Downstream boosts would undo
 // its ceiling and generate severe final-compressor gain reduction.
 if($('lufs_target')?.checked || live.sourceMode==='usb')return 1.0;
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
 const base=outputBoostBase();
 // Reset the boost not only on engine changes, but also USB/file switches.
 const profile=live.activeEngine+':'+live.sourceMode+':lufs='+!!$('lufs_target')?.checked;
 if(live.outputBoostEngine!==profile){
  live.outputBoostEngine=profile;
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
function showLiveMeters(m,neural=false){
 const display=v=>Number.isFinite(v)?Number(v).toFixed(1)+' dBFS':'—';
 const inputDb=neural?m.rms_demod_db:(live.frontMeter?.rms_demod_db??m.rms_demod_db);
 const speakerDb=Number.isFinite(live.passbandSpeakerDb)?live.passbandSpeakerDb:live.outputMeter?.rms_speaker_db;
 if(live.matchGain&&Number.isFinite(inputDb)&&Number.isFinite(speakerDb)){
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
  // The output RMS worklet already performs matched speech level restoration.
  // Adding a second gain loop on USB doubles amplification and repeatedly
  // slams strong RX audio into the final compressor. Keep external loop unity.
  const target=live.sourceMode==='usb'||$('lufs_target')?.checked
    ?1:(matchOn&&speech?1+(wanted-1)*taper:1);
  live.matchGain.gain.value+=(target-live.matchGain.gain.value)*0.03;
 }
 $('rms-demod').textContent=display(inputDb);
 $('rms-speaker').textContent=display(speakerDb);
 setLevelBar('rms-demod-bar',inputDb);setLevelBar('rms-speaker-bar',speakerDb);
 const speech=live.outputMeter?.rms_mode==='classic'?'classic matching':(live.outputMeter?.speech_active?'probable speech':'no confident speech / gain held');
 const vadMeter=live.outputMeter?.vad_enabled && live.outputMeter.vad_fraction!=null && live.outputMeter.vad_age_ms<500?' · VAD speech state '+Math.round(live.outputMeter.vad_fraction*100)+'%':'';
 const gainGuard=live.outputMeter?.vad_gain_inhibit?' · VAD: noise-gain hold':'';
 const align=neural?' · dry-path alignment '+(m.alignment_ms??0)+' ms ('+(m.alignment_source||'measured')+(m.alignment_corr==null?'':', correlation '+m.alignment_corr)+')':'';
 const activity=$('rms-activity');
 if(live.outputBoostNotice){
  activity.textContent=live.outputBoostNotice;
  activity.classList.add('distortion-warning');
 }else{
  const lufsDb=live.outputMeter?.lufs_db,lufsFast=live.outputMeter?.lufs_fast_db;
  const lufsText=(Number.isFinite(lufsDb)||Number.isFinite(lufsFast))
   ?'LUFS '+(Number.isFinite(lufsFast)?Number(lufsFast).toFixed(1):'—')+' short · '+
    (Number.isFinite(lufsDb)?Number(lufsDb).toFixed(1):'—')+' speech-gated → '+
    Number(live.outputMeter?.lufs_target_db??-14).toFixed(0)+' nominal ('+
    Number(live.outputMeter?.lufs_headroom_db??1.5).toFixed(1)+' LU margin) · gain '+
    Number(live.outputMeter?.lufs_gain_db??0).toFixed(1)+' dB · '+
    (live.outputMeter?.lufs_vad_confirmed?'VAD: speech':'VAD: hold / reduce')
   :'LUFS measuring · VAD required for upward makeup';
  activity.textContent='RMS: '+speech+' · gain '+Number(live.outputMeter?.rms_gain_db??0).toFixed(1)+' dB · target '+Number(live.outputMeter?.matching_target_db??0).toFixed(1)+' dB · peak guard '+Number(live.outputMeter?.peak_guard_db??0).toFixed(1)+' dB · pause '+Number(live.outputMeter?.pause_attenuation_db??0).toFixed(1)+' dB · '+lufsText+vadMeter+gainGuard+align+' · output boost '+live.outputBoostCurrent.toFixed(1)+'×';
  activity.classList.remove('distortion-warning');
 }
}
