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
async function loadCredits(){
 const dest=$('credits-list');try{
  const data=await api('/api/credits');dest.replaceChildren();
  for(const item of data.credits||[]){const row=document.createElement('div'),link=document.createElement('a');link.href=item.url;link.target='_blank';link.rel='noopener';link.textContent=item.name;row.style.margin='5px 0';row.append(link,document.createTextNode(' · '+item.version+' — '+item.role));dest.append(row);}
 }catch(e){dest.textContent='Could not retrieve installed versions: '+e.message;}
}
async function checkVersion(){
 const el=$('version-status');
 try{
  const v=await api('/api/version');
  const verified=['app.py','ssb/suppression/cf/engine.py','ssb/interface/interface.html','worklets/live_worklet.js','ssb/suppression/cf/dsp.py','ssb/suppression/cf/broadband_chain.py','ssb/suppression/cf/speech_alc.py'].every(k=>v.asset_hashes?.[k]);
  el.textContent='Running backend v'+v.version+(v.release_build?' · '+v.release_build+' · '+String(v.release_commit||'').slice(0,12):' · source checkout')+' from '+v.app_directory+' · DSP files '+(verified?'present':'INCOMPLETE');
  if(v.version!=='4.6.02'||!verified)el.classList.add('error');
  renderLanAddress(v);
  lanAudio=!!v.lan;
  if(lanAudio&&!isLocalHost())$('remote-listen').hidden=false;
  if(lanAudio){if(isLocalHost())hostBridgeStart();else remoteBridgeStart();}
 }catch(e){el.textContent='Version check failed: this may be an older running server. Quit all SSB Speech Lab windows and launch v4.6.02.';el.classList.add('error');}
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
