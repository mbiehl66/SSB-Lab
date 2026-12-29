/* Host receive audio output, independent of PTT/TX and digital decoder feed. */
let rxOutputConfig=null,rxOutputPromise=Promise.resolve(),rxOutputGeneration=0,rxOutputFeed=null,rxOutputBusy=false;
function rxOutputNotice(text){const e=$('rx-output-status');e.textContent=text;e.hidden=!text;}
/* The browser plays through the computer's sound output. macOS may select the
   radio's own USB codec there when it is connected; say so instead of silence. */
let systemOutputTimer=null;
async function checkSystemOutput(epoch){
 clearTimeout(systemOutputTimer);
 const o=await api('/api/audio/system-output').catch(()=>null);
 if(epoch!==rxOutputGeneration||!live.playing)return;
 rxOutputNotice(o?.radio?'The Mac is sending sound to the radio ('+o.name+'), not to its speakers. Choose the speakers under Sound → Output in the Mac’s settings.':'');
 // Clear the notice soon after the setting is corrected.
 if(o?.radio)systemOutputTimer=setTimeout(()=>{if(epoch===rxOutputGeneration)checkSystemOutput(epoch);},5000);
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
 const fldigi=appMode==='digital'&&fldigiMode($('digital-mode').value)&&$('fldigi-audio-route').checked;
 detachRxOutput();rxOutputConfig=null;if(live.browserOutputGain)live.browserOutputGain.gain.value=1;
 rxOutputPromise=rxOutputPromise.catch(()=>{}).then(async()=>{
  if(epoch!==rxOutputGeneration)return;
  if(!live.playing||!fldigi){
   await api('/api/audio/output/stop','POST',{});
   rxOutputNotice('');
   if(live.playing)checkSystemOutput(epoch);
   return;
  }
  const c=await api('/api/audio/output/config','POST',{monitor:'',fldigi:true});
  if(epoch!==rxOutputGeneration)return;
  rxOutputConfig=c;
  if(live.browserOutputGain)live.browserOutputGain.gain.value=c.monitor?0:1;
  const state=c.fldigi?'fldigi audio → '+c.fldigi:fldigi?'BlackHole unavailable; choose/install it in Audio MIDI Setup':'';
  rxOutputNotice(state);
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
