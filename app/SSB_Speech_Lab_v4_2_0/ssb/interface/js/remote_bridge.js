function bestLanUrl(v){
 const urls=v.lan_urls||[];
 // The numeric address avoids mDNS, which can advertise loopback and IPv6
 // entries that a remote browser tries before the reachable IPv4 address.
 return urls.find(u=>/^https?:\/\/\d{1,3}(\.\d{1,3}){3}[:/]/.test(u))||urls[0]||'';
}
function renderLanAddress(v){
 const el=$('lan-address'),btn=$('lan-enable');
 if(btn){
  btn.hidden=!isLocalHost();
  btn.classList.toggle('active',!!v.lan);
  btn.setAttribute('aria-pressed',String(!!v.lan));
 }
 if(!el)return;
 const ip=(v.lan_addresses||[])[0],port=v.lan_port||50030,url=bestLanUrl(v);
 if(v.lan&&url){
  const a=document.createElement('a');a.href=url;a.textContent=url;
  el.textContent='Local network: ';el.appendChild(a);
  return;
 }
 el.textContent=ip?'Local network: '+ip+':'+port+' · access is off':'Local network: no Wi-Fi address found';
}
async function toggleNetworkAccess(){
 const b=$('lan-enable');
 if(!b)return;
 const stopping=b.classList.contains('active');
 b.disabled=true;b.textContent=stopping?'Stopping…':'Starting…';
 try{
  const v=await api(stopping?'/api/lan/stop':'/api/lan/start','POST',{});
  renderLanAddress(v);
  lanAudio=!!v.lan;
  if(lanAudio){hostBridgeStart();shareStart();}
  else{
   shareStop();hostLoop=false;
   if(hostBridgeTimer){clearInterval(hostBridgeTimer);hostBridgeTimer=null;}
  }
  msg(lanAudio?'Network access on. Open '+(bestLanUrl(v)||'the address below')+' on another device on this Wi-Fi.':'Network access off.');
 }catch(e){
  msg('Network access could not '+(stopping?'stop':'start')+': '+e.message,true);
 }finally{
  b.disabled=false;b.textContent='Network';
 }
}
async function checkVersion(){
 const el=$('version-status');
 try{
  const v=await api('/api/version');
  const verified=['app.py','ssb/suppression/cf/engine.py','ssb/interface/interface.html','worklets/live_worklet.js','ssb/suppression/cf/dsp.py','ssb/suppression/cf/broadband_chain.py','ssb/suppression/cf/speech_alc.py'].every(k=>v.asset_hashes?.[k]);
  el.textContent='Running backend v'+v.version+' from '+v.app_directory+' · DSP files '+(verified?'present':'INCOMPLETE');
  if(v.version!=='4.5.13'||!verified)el.classList.add('error');
  renderLanAddress(v);
  lanAudio=!!v.lan;
  if(lanAudio&&!isLocalHost())$('remote-listen').hidden=false;
  if(lanAudio){if(isLocalHost())hostBridgeStart();else remoteBridgeStart();}
 }catch(e){el.textContent='Version check failed: this may be an older running server. Quit all SSB Speech Lab windows and launch v4.5.13.';el.classList.add('error');}
}
/* Network monitor: the host browser publishes its processed audio as int16 PCM;
   remote devices play that stream. Publishing needs the LAN listener, and both
   directions are key-gated by the server. */
function isLocalHost(){return ['127.0.0.1','localhost','[::1]','::1'].includes(location.hostname);}
function shareStart(){
 if(!lanAudio||!isLocalHost()||shareNode||!live.ctx||!live.matchLimiter||!live.silent)return;
 // 2048 (43 ms) instead of 4096: the monitor path adds one block of latency
 // per hop, and this is the host side of it.
 shareNode=live.ctx.createScriptProcessor(2048,1,1);
 shareNode.onaudioprocess=e=>{
  if(shareBusy||!lanAudio)return;
  const src=e.inputBuffer.getChannelData(0),pcm=new Int16Array(src.length);
  for(let i=0;i<src.length;i++){const v=Math.max(-1,Math.min(1,src[i]));pcm[i]=v<0?v*0x8000:v*0x7fff;}
  shareBusy=true;
  fetch('/api/monitor/feed?rate='+live.ctx.sampleRate,{method:'POST',body:pcm.buffer,headers:{'Content-Type':'application/octet-stream'}}).catch(()=>{}).finally(()=>{shareBusy=false;});
 };
 live.matchLimiter.connect(shareNode);shareNode.connect(live.silent);
 hostTakeover();
}
async function hostTakeover(){
 // The tab that produces audio must be the one mirrored to remote devices.
 if(!lanAudio||!isLocalHost())return;
 try{
  const r=await (await fetch('/api/remote/host',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({id:HOST_ID,build:UI_BUILD,force:true})})).json();
  if(r&&r.stale){staleReload();return;}
  if(r&&r.owner){hostLoop=false;if(hostBridgeTimer){clearInterval(hostBridgeTimer);hostBridgeTimer=null;}hostBridgeStart();shareStart();}
 }catch(e){}
}
function shareStop(){
 const node=shareNode;if(!node)return;
 shareNode=null;node.onaudioprocess=null;
 try{live.matchLimiter?.disconnect(node);}catch(e){}
 try{node.disconnect();}catch(e){}
}
function remotePlayLabel(){
 const b=$('live-play');if(!b)return;
 const usb=live.sourceMode==='usb';
 b.textContent=!hostPlaying?'▶ Play':(usb?(remoteMuted?'Unmute':'Mute'):'Ⅱ Pause');
}
function remoteMuteToggle(){
 remoteMuted=!remoteMuted;
 if(remoteGain&&remoteCtx)remoteGain.gain.setTargetAtTime(remoteMuted?0:1,remoteCtx.currentTime,0.02);
 remotePlayLabel();
}
async function remoteListenToggle(){
 if(remoteOn&&remoteCtx&&remoteCtx.state!=='running'){try{await remoteCtx.resume();}catch(e){}return;}
 return remoteOn?remoteStop():remoteStart();
}
function remoteStop(){
 remoteOn=false;
 try{remoteAbort?.abort();}catch(e){}
 remoteAbort=null;
 if(remoteCtx){try{remoteCtx.close();}catch(e){}remoteCtx=null;}
 remoteGain=null;
 const b=$('remote-listen');if(b){b.textContent='Hear audio';b.classList.remove('active');}
}
async function remoteStart(){
 const b=$('remote-listen');
 if(remoteOn&&remoteCtx){try{await remoteCtx.resume();}catch(e){}return;}
 remoteOn=true;b.textContent='Connecting…';b.classList.add('active');
 const ctx=new (window.AudioContext||window.webkitAudioContext)();
 // Pre-roll only has to cover one network chunk; 350 ms made Play feel slow.
 remoteCtx=ctx;remoteNext=ctx.currentTime+0.15;
 remoteGain=ctx.createGain();remoteGain.gain.value=remoteMuted?0:1;remoteGain.connect(ctx.destination);
 // Without a gesture resume() may never settle; never await it here.
 ctx.resume().catch(()=>{});
 const ctrl=new AbortController();remoteAbort=ctrl;
 const CHUNK=1024;
 let pos=0,pending=new Int16Array(0),streamRate=48000;
 const schedule=samples=>{
  const buf=ctx.createBuffer(1,samples.length,streamRate),d=buf.getChannelData(0);
  for(let i=0;i<samples.length;i++)d[i]=samples[i]/32768;
  const src=ctx.createBufferSource();src.buffer=buf;src.connect(remoteGain);
  if(remoteNext<ctx.currentTime+0.05)remoteNext=ctx.currentTime+0.08;
  src.start(remoteNext);remoteNext+=buf.duration;
 };
 try{
  while(remoteOn){
   const res=await fetch('/api/monitor/stream?from='+pos,{signal:ctrl.signal,cache:'no-store'});
   if(!res.ok){const e=await res.json().catch(()=>({}));throw Error(e.error||('HTTP '+res.status));}
   streamRate=Number(res.headers.get('X-Sample-Rate'))||48000;
   pos=Number(res.headers.get('X-Stream-Position')||pos)||0;
   b.textContent='Listening';b.classList.add('active');
   if($('spectrum-kind'))$('spectrum-kind').textContent='Connected · waiting for host audio';
   const reader=res.body.getReader();
   while(remoteOn){
    const {value,done}=await reader.read();
    if(done)break;
    if(!value||!value.length)continue;
    const add=new Int16Array(value.buffer,value.byteOffset,value.byteLength>>1);
    pos+=add.length;
    const merged=new Int16Array(pending.length+add.length);
    merged.set(pending);merged.set(add,pending.length);pending=merged;
    if(ctx.state!=='running'){
     // Keep only the last second of audio while waiting for a user gesture.
     if(pending.length>CHUNK*10)pending=pending.slice(-CHUNK*10);
     b.textContent='Tap to start';
     if($('spectrum-kind'))$('spectrum-kind').textContent='Tap anywhere to start audio';
     continue;
    }
    if(b.textContent!=='Listening')b.textContent='Listening';
    if($('spectrum-kind'))$('spectrum-kind').textContent='Receiving host audio';
    let off=0;
    while(pending.length-off>=CHUNK){schedule(pending.subarray(off,off+CHUNK));off+=CHUNK;}
    if(off)pending=pending.slice(off);
   }
   if(remoteOn)await new Promise(r=>setTimeout(r,400));
  }
 }catch(e){
  if(e.name!=='AbortError'){b.textContent='Stream unavailable';console.warn('Remote monitor:',e.message);}
 }finally{remoteStop();}
}
/* Host/remote bridge. Audio processing lives in the host browser, so remote
   interfaces forward filter changes to it and mirror its display state. */
function remotePage(){return lanAudio&&!isLocalHost();}
function remoteCommand(cmd){
 if(!remotePage())return false;
 fetch('/api/remote/command',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(cmd)}).catch(()=>{});
 return true;
}
const REMOTE_RANGE_IDS=['band_low','band_high','notch_frequency','blank_threshold','blank_max_ms','notch','notch_width','notch_threshold','nr','multi_strength','mask_strength','gate_threshold','gate_depth','gate_hold','gate_release','gain'];
function applyRemoteSettings(p,send=true){
 if(!p)return;
 applyingRemoteParams=true;
 try{
  for(const id of REMOTE_RANGE_IDS){
   const el=$(id);if(!el||!Number.isFinite(Number(p[id])))continue;
   if(!send&&document.activeElement===el)continue;
   el.value=p[id];updateControl(el);
  }
  for(const id of ['enable_blanker','enable_notch','enable_nr','enable_bandpass','enable_gate','notch_manual','adaptive_wide_noise','level_match']){
   if(typeof p[id]!=='boolean')continue;
   const el=$(id);if(!el)continue;
   if(el.checked!==p[id]){el.checked=p[id];if(id.startsWith('enable_'))toggleStage(el,false);}
  }
  if(p.blanker_mode)$('blanker-mode').value=p.blanker_mode;
  if(Number.isFinite(Number(p.band_order))){$('band_order').value=String(p.band_order);syncBandButtons();}
  if(p.conventional_rms_mode)$('output-rms-mode').value=p.conventional_rms_mode;
  // Output stage: loudness, speech floor and VAD live in the same worklet.
  if(typeof p.lufs_target==='boolean')$('lufs_target').checked=p.lufs_target;
  if(typeof p.audible_target_enabled==='boolean')$('audible-target-enable').checked=p.audible_target_enabled;
  if(Number.isFinite(Number(p.audible_target_db))){
   const el=$('audible-target-db');
   if(el){el.value=p.audible_target_db;const o=$('audible-target-label');if(o)o.textContent=el.value+' dBFS';}
  }
  if(p.vad_mode&&$('vad-mode').value!==p.vad_mode){
   $('vad-mode').value=p.vad_mode;live.vadError=false;stopVad();
  }
  if(p.chain_enabled)for(const key of ['spectral','mask','multi']){const el=$('chain_'+key);if(el)el.checked=!!p.chain_enabled[key];}
  if(p.chain_strength)for(const [key,id] of [['spectral','nr'],['multi','multi_strength'],['mask','mask_strength']]){
   const el=$(id);if(!el||!Number.isFinite(Number(p.chain_strength[key])))continue;
   if(!send&&document.activeElement===el)continue;
   el.value=p.chain_strength[key];updateControl(el);
  }
  if(Array.isArray(p.chain_order)){
   const list=$('chain-list');
   for(const key of p.chain_order){const card=list.querySelector('[data-chain="'+key+'"]');if(card)list.appendChild(card);}
  }
  syncGateProfile();syncChainVisuals();syncBandCentre();syncBandButtons();syncQuickSwitches();
 }finally{applyingRemoteParams=false;}
 if(send)sendLiveSettings();
}
/* A remote page can only ask the host to do these things: the host owns the
   radio, the live capture, the decoders and the processed audio. */
async function remoteApplyAudioDevice(cmd){
 const sel=$('usb-monitor-device');if(!sel)return;
 const id=cmd.id==null?'':String(cmd.id);
 if(![...sel.options].some(o=>o.value===id))await usbDevices(true).catch(()=>{});
 if([...sel.options].some(o=>o.value===id))sel.value=id;
 usbManualDevice=true;
 const details=$('usb-device-details');if(details)details.open=false;
 await applyUsbDevice();
}
async function remoteDigitalStart(cmd){
 try{await digitalLoad();}catch(e){}
 const sel=$('digital-mode');
 if(cmd.mode&&sel&&[...sel.options].some(o=>o.value===cmd.mode))sel.value=cmd.mode;
 if(cmd.psk_mod)digitalPskMod=cmd.psk_mod==='qpsk'?'qpsk':'bpsk';
 if(cmd.psk_rate)digitalPskRate=Number(cmd.psk_rate)===63?63:31;
 if(Number.isFinite(Number(cmd.tone_hz))&&cmd.tone_hz!=null)$('digital-tone').value=String(digitalToneHzClamp(cmd.tone_hz));
 if(cmd.reverse!=null)$('digital-qpsk-reverse').checked=!!cmd.reverse;
 if(cmd.qpsk_tracking!=null)$('digital-qpsk-tracking').checked=!!cmd.qpsk_tracking;
 digitalPskRefresh();
 if(Number.isFinite(Number(cmd.wpm)))$('digital-wpm').value=String(Math.round(Number(cmd.wpm)));
 if(Number.isFinite(Number(cmd.lo)))$('band_low').value=String(Math.round(Number(cmd.lo)));
 if(Number.isFinite(Number(cmd.hi)))$('band_high').value=String(Math.round(Number(cmd.hi)));
 if(!live.playing){
  await usbStart();
  if(!live.playing){
   // Say why instead of silently doing nothing: the remote shows this text.
   $('digital-status').textContent='Decoder not started: the host audio input is not running.';
   return;
  }
 }
 if(appMode!=='digital')await setAppMode('digital');
 else await digitalReset(true);
}
async function applyRemoteCommand(cmd){
 try{
  if(cmd.type==='settings')applyRemoteSettings(cmd.params,true);
  else if(cmd.type==='engine')selectEnhancementEngine(cmd.value);
  else if(cmd.type==='listening')selectListeningMode(cmd.value);
  else if(cmd.type==='band_order')selectBandOrder(cmd.value);
  else if(cmd.type==='digital_band')setDigitalBand(cmd.value);
  else if(cmd.type==='preset')setBandPreset(cmd.value);
  else if(cmd.type==='band')setBandEdges(cmd.low,cmd.high);
  else if(cmd.type==='toggle')quickToggle(cmd.id);
  else if(cmd.type==='suppress')stepSuppressionLevel(cmd.delta);
  else if(cmd.type==='app_mode')await setAppMode(cmd.value);
  else if(cmd.type==='tune')tuneRigBy(Number(cmd.delta)||0);
  else if(cmd.type==='audio_device')await remoteApplyAudioDevice(cmd);
  else if(cmd.type==='digital_start')await remoteDigitalStart(cmd);
  else if(cmd.type==='digital_stop')await digitalStop();
  else if(cmd.type==='digital_reset')await digitalReset(true);
  else if(cmd.type==='digital_send'){
   if(cmd.mode&&['rtty','psk31','psk63','qpsk31','qpsk63'].includes(cmd.mode)){
    $('digital-mode').value=cmd.mode==='rtty'?'rtty':'psk';
    if(cmd.mode!=='rtty'){digitalPskMod=cmd.mode.startsWith('qpsk')?'qpsk':'bpsk';digitalPskRate=cmd.mode.endsWith('63')?63:31;}
    digitalPskRefresh();
   }
   if(Number.isFinite(Number(cmd.tone_hz))&&cmd.tone_hz!=null)$('digital-tx-tone').value=String(digitalToneHzClamp(cmd.tone_hz));
   if(cmd.ptt!=null)$('digital-ptt').checked=!!cmd.ptt;
   $('digital-tx-text').value=String(cmd.text||'');
   await digitalSend();
  }
  else if(cmd.type==='digital_abort')await digitalAbort();
  else if(cmd.type==='digital_ptt'){
   if(!!cmd.on!==digitalPttOn)await digitalPttToggle();
  }
  else if(cmd.type==='transport'){
   if(cmd.action==='stop'){if(live.playing)liveStop();}
   else if(cmd.action==='play'){
    if(live.playing||$('live-play').disabled)return;
    // A remote Play means "start the radio" unless a recording is loaded.
    if(cmd.prefer==='usb'){
     if(!$('tabusb').checked)tab('usb');
     else usbStart().catch(e=>msg('Live input failed: '+e.message,true));
    }else livePlay();
   }
   else if(live.playing)liveStop();else livePlay();
  }
  else if(cmd.type==='source')tab(cmd.value);
 }catch(e){console.warn('Remote command failed',cmd,e);}
}
function packCurve(a,bins){
 if(!a||!a.length)return null;
 const out=new Array(bins);
 for(let i=0;i<bins;i++)out[i]=+(a[Math.round(i*(a.length-1)/(bins-1))]||0).toFixed(1);
 return out;
}
function publishHostState(){
 if(remotePage()||!lanAudio)return;
 const raw=liveSpectrum||spectrumData,proc=liveProcessedSpectrum;
 const body={
  id:HOST_ID,build:UI_BUILD,
  playing:!!live.playing,source:live.playing?live.sourceMode:($('tabusb').checked?'usb':'file'),
  muted:!!live.muted,
  engine:suppressionOn()?$('live-engine').value:'off',
  band:{low:Number($('band_low').value),high:Number($('band_high').value),order:Number($('band_order').value),centre:Number($('band_shift').value),bandpass:$('enable_bandpass').checked},
  meter:{demod:$('rms-demod').textContent,speaker:$('rms-speaker').textContent,snr:$('snr-text').textContent},
  status:$('live-status')?.textContent||'',
  // Packed curves always span 0..3500 Hz regardless of the source bin spacing.
  raw:packCurve(raw,160),rawStep:raw?SPECTRUM_MAX_HZ/159:0,
  proc:packCurve(proc,160),procStep:proc?SPECTRUM_MAX_HZ/159:0,
  levels:{demod:$('rms-demod-bar')?.style.width||'',speaker:$('rms-speaker-bar')?.style.width||'',
          snr:$('snr-bar')?.style.width||'',snrLevel:$('snr-bar')?.dataset.level||''},
  notches:autoNotches.map(n=>({freq:Math.round(n.freq),width:Math.round(n.width||8)})),
  notch:$('enable_notch').checked,
  params:liveParams(),
  controls:{
   blanker:$('enable_blanker').checked,notch:$('enable_notch').checked,nr:$('enable_nr').checked,
   bandpass:$('enable_bandpass').checked,solar:$('solar_comb').checked,furnace:$('furnace_comb').checked,
   gate:$('enable_gate').checked,chain:chainEnabled(),level:suppressionLevel,
   levelText:$('suppression-values')?.textContent||'',levelLabel:$('suppression-label')?.textContent||'',
   mode:listeningMode
  },
  appMode,
  rigHz:Number.isFinite(live.rigHz)?live.rigHz:null,
  // The host owns the latency figure; a remote page can only mirror it.
  delay:{ms:Math.round(live.delaySmoothedMs||0),text:$('input-delay')?.textContent||'',title:$('input-delay')?.title||''},
  // Built-in CW and fldigi text live in the host browser; the remote mirrors it.
  digital:{mode:$('digital-mode').value,status:$('digital-status')?.textContent||'',
           // The multi decoder keeps its text per channel, so publish the same
           // rendered transcript the host shows, not the raw single-stream text.
           text:String((typeof digitalTranscriptText==='function'?digitalTranscriptText():digitalTextRaw)||'').slice(-8000),
           tx:!!digitalPttOn,tools:$('digital-tools')?.textContent||''},
  voice:{ptt:!!voiceState.ptt,vox:!!voiceState.vox,error:voiceState.error||'',
         remoteInput:!!live.remoteMic.on},
  ts:Date.now()
 };
 fetch('/api/remote/state',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  .then(r=>r.json()).then(r=>{
   if(r&&r.stale){staleReload();return;}
   if(r&&r.owner===false)hostBridgeLose();
  }).catch(()=>{});
}
function hostBridgeLose(){
 hostLoop=false;
 if(hostBridgeTimer){clearInterval(hostBridgeTimer);hostBridgeTimer=null;}
 setTimeout(()=>{if(!hostBridgeTimer)hostBridgeStart();},1500);
}
async function hostCommandLoop(){
 while(hostLoop){
  try{
   const r=await (await fetch('/api/remote/commands?since='+hostCmdSeq+'&wait=1&id='+HOST_ID+'&build='+UI_BUILD)).json();
   if(r.stale){staleReload();return;}
   if(r.owner===false){hostBridgeLose();return;}
   if((r.seq||0)>hostCmdSeq){
    // Commands may start audio or a decoder, so run them one at a time.
    for(const c of (r.commands||[]))await applyRemoteCommand(c);
    hostCmdSeq=r.seq;
   }
   publishHostState();
  }catch(e){await new Promise(res=>setTimeout(res,800));}
 }
}
function hostBridgeStart(){
 if(hostBridgeTimer||hostClaimPending||!lanAudio||!isLocalHost())return;
 // One localhost tab owns publishing and command consumption; others wait.
 const claim=async()=>{
  hostClaimPending=true;
  try{
   const r=await (await fetch('/api/remote/host',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:HOST_ID,build:UI_BUILD})})).json();
   hostClaimPending=false;
   // An old page can never own the bridge; retrying would leave every remote
   // control queued forever, so reload instead of waiting.
   if(r.stale){staleReload();return;}
   if(!r.owner){setTimeout(()=>{if(!hostBridgeTimer)hostBridgeStart();},2000);return;}
   const init=await (await fetch('/api/remote/commands?since=0&id='+HOST_ID)).json();
   hostCmdSeq=init.seq||0;publishHostState();
   hostLoop=true;hostBridgeTimer=setInterval(publishHostState,250);
   hostCommandLoop();shareStart();
  }catch(e){
   hostClaimPending=false;setTimeout(()=>{if(!hostBridgeTimer)hostBridgeStart();},2000);
  }
 };
 claim();
}
function applyRemoteState(s){
 remoteLastState=s;
 if(typeof s.playing==='boolean')hostPlaying=s.playing;
 if(s.source){
  const usb=s.source==='usb';
  live.sourceMode=usb?'usb':'file';
  $('pane-file').classList.toggle('hidden',usb);$('pane-usb').classList.toggle('hidden',!usb);
  $('tabfile').checked=!usb;$('tabusb').checked=usb;
 }
 if(typeof s.playing==='boolean'||s.source)remotePlayLabel();
 if(s.band&&!bandDragging){
  const lo=$('band_low'),hi=$('band_high');
  lo.value=s.band.low;hi.value=s.band.high;
  $('band_low_out').textContent=formats.band_low(s.band.low);
  $('band_high_out').textContent=formats.band_high(s.band.high);
  $('band_order').value=String(s.band.order);syncBandButtons();
  $('band_shift').value=s.band.centre;syncBandCentre();syncBandButtons();
  $('enable_bandpass').checked=!!s.band.bandpass;
 }
 if(s.engine){
  suppressionEnabled=s.engine!=='off';
  if(s.engine!=='off')$('live-engine').value=s.engine;
  syncEngineButtons();
 }
 if(s.controls){
  const c=s.controls,setCheck=(id,value)=>{const el=$(id);if(el)el.checked=!!value;};
  const setStage=(id,value)=>{
   const el=$(id);if(!el)return;
   const on=!!value;
   if(el.checked!==on){el.checked=on;toggleStage(el,false);}
  };
  setStage('enable_blanker',c.blanker);
  setStage('enable_notch',c.notch);
  setStage('enable_nr',c.nr);
  setStage('enable_bandpass',c.bandpass);
  setCheck('solar_comb',c.solar);
  setCheck('furnace_comb',c.furnace);
  setCheck('enable_gate',c.gate);
  if(c.chain)for(const key of ['spectral','mask','multi'])setCheck('chain_'+key,c.chain[key]);
  if(Number.isFinite(c.level))suppressionLevel=c.level;
  if(c.mode&&c.mode!==listeningMode){listeningMode=c.mode;updateListeningModeButtons();}
  syncQuickSwitches();updateSuppressionButtons();refreshProcessingPanels();
  if(c.levelText&&$('suppression-values'))$('suppression-values').textContent=c.levelText;
  if(c.levelLabel&&$('suppression-label'))$('suppression-label').textContent=c.levelLabel;
 }
 if(s.params)applyRemoteSettings(s.params,false);
 if(s.meter){
  $('rms-demod').textContent=s.meter.demod;$('rms-speaker').textContent=s.meter.speaker;$('snr-text').textContent=s.meter.snr;
 }
 if(s.levels){
  const d=$('rms-demod-bar'),sp=$('rms-speaker-bar'),sn=$('snr-bar');
  if(d)d.style.width=s.levels.demod||'0%';
  if(sp)sp.style.width=s.levels.speaker||'0%';
  if(sn){sn.style.width=s.levels.snr||'0%';if(s.levels.snrLevel)sn.dataset.level=s.levels.snrLevel;}
 }
 if(typeof s.status==='string'){const ls=$('live-status');if(ls)ls.textContent=s.status;}
 // Mode and dial frequency are host decisions: mirror them, never drive them.
 if(s.appMode&&s.appMode!==appMode&&typeof applyAppModeVisual==='function')applyAppModeVisual(s.appMode);
 if(Number.isFinite(s.rigHz))updateRigBar(s.rigHz);
 // The host's real input-to-speaker latency, not a local guess.
 if(s.delay){
  const el=$('input-delay');
  if(el){el.textContent=s.delay.text||'— ms';el.title=s.delay.title||'';}
 }
 if(s.digital){
  const sel=$('digital-mode');
  if(sel&&s.digital.mode&&[...sel.options].some(o=>o.value===s.digital.mode))sel.value=s.digital.mode;
  if(typeof s.digital.text==='string'){const t=$('digital-text');if(t)t.textContent=s.digital.text;}
  if(s.digital.status){const st=$('digital-status');if(st)st.textContent=s.digital.status;}
  if(s.digital.tools){const tl=$('digital-tools');if(tl)tl.textContent=s.digital.tools;}
  if(typeof s.digital.tx==='boolean')digitalPttState(s.digital.tx);
 }
 if(s.voice){
  const p=$('voice-ptt'),v=$('voice-vox');
  if(p)p.classList.toggle('active',!!s.voice.ptt);
  if(v)v.classList.toggle('active',!!s.voice.vox);
  if(s.voice.error||s.voice.ptt||s.voice.vox)
   voiceSetStatus(s.voice.error?('TX: '+s.voice.error):(s.voice.ptt?'Transmitting':(s.voice.vox?'VOX armed':'Ready')),!!s.voice.error);
 }
 drawSpectrum();
}
function remoteNotice(msg){const el=$('live-status');if(el&&el.textContent!==msg)el.textContent=msg;}
async function remoteStateTick(){
 try{
  const r=await (await fetch('/api/remote/state')).json();
  if(r&&r.ui_build&&r.ui_build!==UI_BUILD){staleReload();return;}
  const fresh=r&&r.state&&(r.host_connected||Date.now()-(r.state.ts||0)<5000);
  if(fresh)applyRemoteState(r.state);
  else remoteNotice('No host page is reporting. Open or reload SSB Speech Lab on the laptop, then press Play here.');
 }catch(e){remoteNotice('Cannot reach the app: '+e.message);}
}
function remoteBridgeStart(){
 if(remoteStateTimer||!remotePage())return;
 // 250 ms: faster waterfall rows and a fresher mirror, still light on the LAN.
 remoteStateTimer=setInterval(remoteStateTick,250);remoteStateTick();
 // The mode list comes from the server, so the mirrored selection can render.
 if(typeof digitalLoad==='function')digitalLoad().catch(()=>{});
 // Page startup ran the host microphone list before LAN state was known; now
 // that this really is a remote page, list this device's microphones instead.
 voiceDevices().catch(()=>{});
 // Do not open the audio stream before a gesture. On iPad Safari the context
 // stays suspended and the first tap on "Hear audio" used to stop the already
 // connected stream instead of starting playback.
 document.addEventListener('pointerdown',()=>{
  if(!remotePage())return;
  if(!remoteOn)remoteStart();
  else if(remoteCtx&&remoteCtx.state!=='running')remoteCtx.resume().catch(()=>{});
 });
}
let voiceState={ptt:false,vox:false,available:true,error:''},voiceSensitivityTimer=null,voiceHolds=new Set(),voiceLocalHeld=false;
