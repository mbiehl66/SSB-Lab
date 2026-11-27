/* Host receive audio output, independent of PTT/TX and digital decoder feed. */
let rxOutputConfig=null,rxOutputPromise=Promise.resolve(),rxOutputGeneration=0,rxOutputFeed=null,rxOutputBusy=false;
function rxOutputNotice(text){const e=$('rx-output-status');e.textContent=text;e.hidden=!text;}
async function scanRxOutputs(){
 const sel=$('rx-output');if(remotePage()){sel.disabled=true;rxOutputNotice('Output selected on host Mac');return;}
 const saved=localStorage.getItem('ssbRxOutput')||'',r=await api('/api/audio/outputs');
 sel.replaceChildren(new Option('System default (direct)',''));
 for(const d of r.devices||[])if(![...sel.options].some(o=>o.value===d.name))sel.add(new Option(d.name,d.name));
 sel.value=[...sel.options].some(o=>o.value===saved)?saved:'';
}
function detachRxOutput(){
 if(!rxOutputFeed)return;
 try{live.finalAnalyser?.disconnect(rxOutputFeed);}catch(e){}
 try{rxOutputFeed.disconnect();}catch(e){}
 rxOutputFeed.onaudioprocess=null;rxOutputFeed=null;
}
function stopRxOutput(){
 ++rxOutputGeneration;detachRxOutput();rxOutputConfig=null;
 if(live.browserOutputGain)live.browserOutputGain.gain.value=1;
 rxOutputPromise=rxOutputPromise.catch(()=>{}).then(()=>api('/api/audio/output/stop','POST',{}).catch(()=>{}));
}
function syncRxOutput(){
 if(remotePage())return Promise.resolve();
 const epoch=++rxOutputGeneration;
 const monitor=$('rx-output').value||'';
 const fldigi=appMode==='digital'&&fldigiMode($('digital-mode').value)&&$('fldigi-audio-route').checked;
 detachRxOutput();rxOutputConfig=null;if(live.browserOutputGain)live.browserOutputGain.gain.value=1;
 rxOutputPromise=rxOutputPromise.catch(()=>{}).then(async()=>{
  if(epoch!==rxOutputGeneration)return;
  if(!live.playing||(!monitor&&!fldigi)){if(live.ctx?.setSinkId)await live.ctx.setSinkId('').catch(()=>{});await api('/api/audio/output/stop','POST',{});rxOutputNotice('');return;}
  let nativeMonitor=monitor;
  // Prefer direct browser device routing where the host browser supports it.
  if(live.ctx?.setSinkId){
   try{
    const devs=await navigator.mediaDevices.enumerateDevices();
    const found=devs.filter(d=>d.kind==='audiooutput'&&d.label===monitor);
    if(monitor&&found.length===1){await live.ctx.setSinkId(found[0].deviceId);nativeMonitor='';}
    else await live.ctx.setSinkId('');
   }catch(e){nativeMonitor=monitor;await live.ctx.setSinkId('').catch(()=>{});}
  }
  if(epoch!==rxOutputGeneration)return;
  const c=await api('/api/audio/output/config','POST',{monitor:nativeMonitor,fldigi});
  if(epoch!==rxOutputGeneration)return;
  rxOutputConfig=c;
  if(live.browserOutputGain)live.browserOutputGain.gain.value=c.monitor?0:1;
  const state=c.fldigi?'fldigi audio → '+c.fldigi:fldigi?'BlackHole unavailable; choose/install it in Audio MIDI Setup':'';
  rxOutputNotice([c.monitor?'RX → '+c.monitor+' (buffered)':monitor?'RX → '+monitor:'',state].filter(Boolean).join(' · '));
  if(!c.monitor&&!c.fldigi)return;
  const node=live.ctx.createScriptProcessor(2048,1,1);rxOutputFeed=node;
  node.onaudioprocess=e=>{
   if(epoch!==rxOutputGeneration||rxOutputBusy||!live.playing)return;
   rxOutputBusy=true;
   const body=new Blob([new Float32Array(e.inputBuffer.getChannelData(0)).buffer]);
   api('/api/audio/output/feed?token='+c.token+'&muted='+(live.muted?1:0),'POST',body)
    .catch(err=>{if(epoch===rxOutputGeneration){stopRxOutput();rxOutputNotice('RX audio route failed: '+err.message+'; using system output. Retrying…');setTimeout(()=>{if(live.playing&&rxOutputGeneration===epoch+1)syncRxOutput();},1500);}})
    .finally(()=>{rxOutputBusy=false;});
  };
  live.finalAnalyser.connect(node);node.connect(live.silent);
 }).catch(e=>{if(epoch===rxOutputGeneration){detachRxOutput();rxOutputConfig=null;if(live.browserOutputGain)live.browserOutputGain.gain.value=1;rxOutputNotice('Output unavailable: '+e.message+'; using system output');}});
 return rxOutputPromise;
}
function rxOutputChanged(){localStorage.setItem('ssbRxOutput',$('rx-output').value);syncRxOutput();}
