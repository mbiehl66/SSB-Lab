/* Reuse the existing UI as a receive-only thin console. No receiver DSP. */
'use strict';
window.SSB_THIN_CLIENT=(()=>{
 let ready=false,pending=null,timer=null,tail=Promise.resolve(),busy=0,reading=false,mirroring=false,ws=null,node=null,epoch=0,mode='normal',playMode=null,stats={};
 function disable(){
  for(const id of ['tabfile','source','live-record','startrec','stoprec','rig-owner','usb-monitor-device','if-mode-btn','auto-off-min','quit-app','voice-ptt','voice-vox','voice-input','voice-power','digital-tx-button','digital-tx-text','digital-ptt','digital-tx-volume','neural-buffer','neural-block','adjacent_unused_placeholder']){
   const e=document.getElementById(id);if(e){e.disabled=true;e.title='Not available in the thin receive console';}
  }
  for(const e of document.querySelectorAll('[data-setting="neural-buffer"],[data-setting="neural-block"]'))e.disabled=true;
  if($('remote-listen'))$('remote-listen').hidden=false;
  if($('lan-enable'))$('lan-enable').hidden=true;
  if($('digital-launch'))$('digital-launch').textContent='';
  if($('voice-status'))$('voice-status').textContent='Receive only · use legacy app for TX';
 }
 async function init(){
  const v=await api('/api/version');
  $('version-status').textContent='Radio server v'+v.version+' · thin client';
  $('lan-address').textContent='Server-owned receiver · '+location.host;
  lanAudio=true;ready=true;
  await state();await digitalLoad().catch(()=>{});disable();
  if(!remoteStateTimer)remoteStateTimer=setInterval(state,250);
 }
 function enrich(c){
  if(c.type==='settings')return {...c,params:{...c.params,adjacent_enable:$('adjacent_enable').checked,adjacent_frequency:Number($('adjacent_frequency').value),adjacent_width:Number($('adjacent_width').value),furnace_filter_low:$('furnace_filter_low').checked,solar_margin:Number($('solar-margin').value)},solar:$('solar_comb').checked,furnace:$('furnace_comb').checked,
   wet:Number($('neural-wet').value)/100,artifact:$('neural-artifact').value,input_guard:$('dpdf-input-guard').checked};
  if(c.type==='app_mode'&&c.value==='digital')return {...c,mode:$('digital-mode').value||'cw_deepcw_multi',wpm:Number($('digital-wpm').value),lo:Number($('band_low').value),hi:Number($('band_high').value)};
  return c;
 }
 function send(c){
  busy++;
  tail=tail.catch(()=>{}).then(()=>api('/api/remote/command','POST',c)).catch(e=>msg('Server: '+e.message,true)).finally(()=>{busy--;if(!busy&&!pending)state();});
 }
 function flush(){clearTimeout(timer);timer=null;if(pending){const p=pending;pending=null;send(p);}}
 function command(c){
  if(!ready||mirroring)return;
  if(c.type==='settings'){pending=enrich(c);clearTimeout(timer);timer=setTimeout(flush,180);return;}
  flush();send(enrich(c));
 }
 async function state(){
  if(!ready||busy||pending||reading)return;
  reading=true;
  try{
   const r=await api('/api/remote/state');if(busy||pending)return;
   const s=r.state,t=s.thin;mode=t.mode;
   mirroring=true;applyRemoteState(s);setIfMode(t.input,false);
   for(const k of ['adjacent_enable','furnace_filter_low'])$(k).checked=!!s.params[k];
   for(const k of ['adjacent_frequency','adjacent_width']){if(document.activeElement!==$(k)){$(k).value=s.params[k];updateControl($(k));}}
   if(document.activeElement!==$('solar-margin')){$('solar-margin').value=s.params.solar_margin;$('solar-margin-out').textContent=s.params.solar_margin+' Hz';}
   if(t.sideband)$('if-sideband').value=t.sideband.policy;
   $('neural-wet').value=String(Math.round(t.wet*100));$('neural-artifact').value=t.artifact;
   $('dpdf-input-guard').checked=t.input_guard;
   $('neural-wet-readout').textContent=Math.round(t.wet*100)+'% neural';
   if(t.model_buffer!=null)$('neural-buffer').value=String(t.model_buffer);
   if(t.model_packet!=null)$('neural-block').value=String(t.model_packet);
   syncNeuralButtons();
   const o=t.output||{};
   if($('rms-activity'))$('rms-activity').textContent='Server DSP'+(o.qso_active?' · QSO gain '+Number(o.qso_gain_db||0).toFixed(1)+' dB · missing evidence '+o.qso_missing_frames:'');
   if($('vad-status'))$('vad-status').textContent=o.qso_active?'VAD: server QSO · +1300 ms':mode==='contest'?'VAD: Contest low-latency path':'VAD: server '+s.params.vad_mode;
   if($('input-delay'))$('input-delay').title='Server DSP only; launch capture/transport profile '+t.capture_profile+' · client buffer '+(stats.buffer_ms??'—')+' ms';
   disable();
   if(remoteOn&&playMode!==mode){stop();$('remote-listen').textContent='Reconnect audio';}
  }catch(e){remoteNotice('Radio server: '+e.message);}finally{mirroring=false;reading=false;}
 }
 async function start(){
  if(remoteOn){if(remoteCtx?.state!=='running')await remoteCtx.resume();return;}
  const id=++epoch;remoteOn=true;playMode=mode;const b=$('remote-listen');b.textContent='Connecting…';
  try{
   if(!window.isSecureContext)throw Error('Trusted HTTPS or localhost required');
   const ctx=new AudioContext({latencyHint:'interactive',sampleRate:48000});remoteCtx=ctx;
   await ctx.resume();await ctx.audioWorklet.addModule('/adaptive_player.js');if(id!==epoch)return;
   node=new AudioWorkletNode(ctx,'radio-adaptive-player',{numberOfInputs:0,outputChannelCount:[1],processorOptions:{contest:mode==='contest'}});
   remoteGain=ctx.createGain();remoteGain.gain.value=remoteMuted?0:1;
   node.connect(remoteGain).connect(ctx.destination);node.port.onmessage=e=>stats=e.data;
   ws=new WebSocket((location.protocol==='https:'?'wss:':'ws:')+'//'+location.host+'/v1/listen');
   ws.binaryType='arraybuffer';
   ws.onmessage=e=>{if(id!==epoch)return;const a=e.data;if(a.byteLength<=28||(a.byteLength-28)%4)return;
    const d=new DataView(a),seq=d.getUint32(0,true)+4294967296*d.getUint32(4,true),samples=new Float32Array(a.slice(28));
    node.port.postMessage({seq,gap:!!(d.getUint32(24,true)&3),samples},[samples.buffer]);};
   ws.onopen=()=>{if(id===epoch){b.textContent='Listening';b.classList.add('active');remotePlayLabel();}};
   ws.onclose=()=>{if(id===epoch){stop();b.textContent='Reconnect audio';}};
  }catch(e){if(id===epoch){stop();msg(e.message,true);}}
 }
 function stop(){
  epoch++;remoteOn=false;ws?.close();ws=null;node?.disconnect();node=null;
  remoteCtx?.close().catch(()=>{});remoteCtx=null;remoteGain=null;
  const b=$('remote-listen');b.textContent='Hear audio';b.classList.remove('active');remotePlayLabel();
 }
 return {init,command,start,stop,state,ready:()=>ready};
})();
window.addEventListener('pagehide',()=>window.SSB_THIN_CLIENT.stop());
