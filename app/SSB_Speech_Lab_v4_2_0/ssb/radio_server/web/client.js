'use strict';
const $=id=>document.getElementById(id);let ctx,node,audio,scope,timer,digitalTimer,generation=0,playback={},server={},digitalCursor=0;
const wsURL=path=>(location.protocol==='https:'?'wss:':'ws:')+'//'+location.host+path;
const status=s=>$('status').textContent=s;
async function api(path,options={}){const r=await fetch(path,options);if(!r.ok)throw Error(await r.text()||r.status);return r.json();}
function stop(){$('sideband').disabled=true;$('signalMode').disabled=true;generation++;clearInterval(timer);timer=null;audio?.close();scope?.close();node?.disconnect();ctx?.close().catch(()=>{});ctx=node=audio=scope=null;status('Disconnected');}
function sideband(s){$('sideband').disabled=!s;if(!s){$('sidebandStatus').textContent='';return;}$('sideband').value=s.policy;$('sidebandStatus').textContent=`Applied ${s.applied.toUpperCase()}${s.policy==='auto'?(s.synchronized?' · synchronized':' · waiting for fresh USB/LSB mode'):''}`;}
function filters(s){for(const k of ['bandpass','notch'])$(k).checked=s[k];for(const k of ['low','high','frequency','width'])$(k).value=s[k];}
function row(s){const c=$('waterfall'),g=c.getContext('2d');if(!s.ok||!s.points?.length){$('scopeStatus').textContent=s.reason||'No scope';return;}
  $('scopeStatus').textContent=`${Math.round(s.lo)} – ${Math.round(s.hi)} Hz`;g.drawImage(c,0,0,c.width,c.height-1,0,1,c.width,c.height-1);
  for(let x=0;x<c.width;x++){const v=Math.max(0,Math.min(1,s.points[Math.floor(x*s.points.length/c.width)]/160));g.fillStyle=`rgb(${Math.round(255*v*v)},${Math.round(220*v)},${Math.round(120+100*v)})`;g.fillRect(x,0,1,1);}}
async function connect(){stop();const id=generation;try{
  if(!window.isSecureContext||!window.AudioContext)throw Error('Use trusted HTTPS (or localhost) for audio playback.');
  ctx=new AudioContext({latencyHint:'interactive',sampleRate:48000});await ctx.resume();if(id!==generation)return;
  await api('/v1/login',{method:'POST',headers:{Authorization:'Bearer '+$('token').value}});$('token').value='';
  server=await api('/v1/state');if(id!==generation)return;if(!server.audio.receiver)throw Error('Server needs --input af or if.');
  sideband(server.audio.sideband);
  if(server.radio.hz)$('hz').value=server.radio.hz;if(server.filters)filters(server.filters);if(server.legacy_dsp){$('signalMode').value=server.legacy_dsp.signal_mode;$('signalMode').disabled=false;}
  if(server.digital_decoder){$('digitalMode').disabled=false;$('digitalStart').disabled=false;$('digitalStop').disabled=false;digitalCursor=server.digital_decoder.text_seq||0;$('digitalStatus').textContent=server.digital_decoder.status;}
  const query=new URLSearchParams(location.search),adaptive=query.get('jitter')==='adaptive';
  await ctx.audioWorklet.addModule(adaptive?'/adaptive_player.js':'/player.js');if(id!==generation)return;
  node=new AudioWorkletNode(ctx,adaptive?'radio-adaptive-player':'radio-player',{outputChannelCount:[1],processorOptions:{contest:server.audio.profile.mode==='contest',fastCatchup:adaptive&&query.get('catchup')==='fast'}});node.connect(ctx.destination);node.port.onmessage=e=>playback=e.data;
  audio=new WebSocket(wsURL('/v1/listen'));audio.binaryType='arraybuffer';audio.onmessage=e=>{if(id!==generation)return;const b=e.data;if(b.byteLength<=28||(b.byteLength-28)%4)return;const d=new DataView(b),seq=d.getUint32(0,true)+4294967296*d.getUint32(4,true);const samples=new Float32Array(b.slice(28));node.port.postMessage({seq,gap:!!(d.getUint32(24,true)&3),samples},[samples.buffer]);};
  audio.onopen=()=>{if(id===generation)status('Listening');};audio.onclose=()=>{if(id===generation){stop();status('Audio closed — reconnect');}};
  scope=new WebSocket(wsURL('/v1/scope'));scope.onmessage=e=>{if(id===generation)row(JSON.parse(e.data));};
  timer=setInterval(async()=>{try{const s=await api('/v1/state');if(id!==generation)return;server=s;sideband(s.audio.sideband);if(s.legacy_dsp){$('signalMode').value=s.legacy_dsp.signal_mode;$('signalModeStatus').textContent=s.legacy_dsp.signal_mode===s.legacy_dsp.applied_signal_mode?'Applied':'Pending';}if(s.digital_decoder)$('digitalStatus').textContent=`${s.digital_decoder.status}${s.digital_decoder.feed_dropped?` · dropped ${s.digital_decoder.feed_dropped}`:''}`;$('stats').textContent=JSON.stringify({mode:s.audio.profile.mode,radio:s.radio,playback,output_latency_ms:ctx.baseLatency*1000,server_continuity:{receiver_resets:s.audio.receiver_resets,input_missing_packets:s.audio.input_missing_packets,raw_handoff:s.audio.raw_handoff,client_evictions:s.audio.client_evictions,client_expired:s.audio.client_expired,send_timeouts:s.audio.send_timeouts,worker_drops:s.audio.dsp_worker?.dropped,worker_state_only:s.audio.dsp_worker?.state_only,event_loop_max_lag_ms:s.audio.event_loop_max_lag_ms}},null,2);}catch(e){if(id===generation)status(e.message);}},500);
}catch(e){if(id===generation){stop();status(e.message);}}}
$('connect').onclick=connect;$('stop').onclick=stop;
$('tune').onclick=async()=>{try{const r=await api('/v1/tune',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({hz:Number($('hz').value)})});status(`Tuned ${r.hz} Hz · CAT ${Math.round(r.cat_ms)} ms`);}catch(e){status(e.message);}};
$('apply').onclick=async()=>{try{const s={};for(const k of ['bandpass','notch'])s[k]=$(k).checked;for(const k of ['low','high','frequency','width'])s[k]=Number($(k).value);filters(await api('/v1/filters',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(s)}));status('Server filters updated');}catch(e){status(e.message);}};
$('sideband').onchange=async()=>{try{sideband(await api('/v1/sideband',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:$('sideband').value})}));}catch(e){status(e.message);}};
$('signalMode').onchange=async()=>{try{const r=await api('/v1/signal-mode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:$('signalMode').value})});$('signalModeStatus').textContent=r.requested===r.applied?'Applied':'Pending';}catch(e){status(e.message);}};
$('digitalStart').onclick=async()=>{try{const r=await api('/v1/digital/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:$('digitalMode').value})});digitalCursor=r.text_seq||0;$('digitalText').textContent='';$('digitalStatus').textContent=r.status;if(!digitalTimer)digitalTimer=setInterval(pollDigital,750);}catch(e){$('digitalStatus').textContent=e.message;}};
$('digitalStop').onclick=async()=>{try{const r=await api('/v1/digital/stop',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});$('digitalStatus').textContent=r.status;}catch(e){$('digitalStatus').textContent=e.message;}};
async function pollDigital(){try{const d=await api('/v1/digital/text?since='+digitalCursor);for(const entry of d.entries){digitalCursor=Math.max(digitalCursor,entry.seq);$('digitalText').textContent=($('digitalText').textContent+entry.text).slice(-15000);}}catch(e){$('digitalStatus').textContent=e.message;clearInterval(digitalTimer);digitalTimer=null;}}
window.addEventListener('pagehide',stop);
