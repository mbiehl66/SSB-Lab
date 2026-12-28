function updateRigOwner(){
 const el=$('rig-owner');if(!el)return;
 const owner=live.radioOwner||'civ';
 el.value=['civ','flrig','kx2','kx3'].includes(owner)?owner:'civ';
 el.title=owner==='civ'?'CI-V owns the IC-7300 port · band scope available'
  :owner==='flrig'?'flrig owns the radio port · band scope unavailable'
  :'Hamlib '+owner.toUpperCase()+' · band scope unavailable';
}
async function setRadioOwner(owner){
 const previous=live.radioOwner||'civ';
 try{
  const body={owner};
  if(owner==='kx2'||owner==='kx3'){
   const saved=localStorage.getItem('ssbHamlibDevice')||'';
   const dev=prompt('Serial device for '+owner.toUpperCase()+' (for example /dev/cu.usbserial-XXXX)',saved);
   if(dev===null){updateRigOwner();return;}
   if(dev.trim()){body.device=dev.trim();localStorage.setItem('ssbHamlibDevice',body.device);}
  }
  const r=await api('/api/radio/owner','POST',body);
  live.radioOwner=r.owner||owner;updateRigOwner();
  msg(owner==='civ'?'Radio port: direct CI-V · band scope available.'
      :owner==='flrig'?'Radio port: flrig · band scope unavailable while flrig owns the port.'
      :'Radio port: Hamlib '+owner.toUpperCase()+' · band scope unavailable.');
  pollRig();
 }catch(e){
  live.radioOwner=previous;updateRigOwner();
  msg('Radio port switch failed: '+e.message,true);
  loadRadioOwner();
 }
}
// Read-only synchronization until the operator explicitly changes a radio control.
let rxControlBusy=false,rxControlGeneration=0,rxControlWriting=false,rxLevelEditing=false,rxGainMode=null;
function showRigRfGain(value){
 const label=Math.round(Number(value)*100/255)+'%';
 $('rig-rf-gain-out').textContent=label;
 $('rig-rf-gain').setAttribute('aria-valuetext',label);
}
function paintRigRxControls(state){
 const gain=$('rig-rx-gain'),slider=$('rig-rf-gain');
 if(!gain||!slider)return;
 const valid=Number.isInteger(state?.rf_gain)&&state.rf_gain>=0&&state.rf_gain<=255;
 slider.disabled=!valid||rxControlWriting;
 if(!rxLevelEditing){
  if(valid){slider.value=String(state.rf_gain);showRigRfGain(state.rf_gain);}
  else $('rig-rf-gain-out').textContent='—';
 }
 const validGain=[0,1,2].includes(state?.preamp)&&typeof state?.att==='boolean';
 rxGainMode=validGain?(state.att?'att':['off','pre1','pre2'][state.preamp]):null;
 gain.disabled=!validGain||rxControlWriting;
 gain.textContent=rxGainMode===null?'PreAmp —':({off:'PreAmp off',pre1:'PreAmp 1',pre2:'PreAmp 2',att:'ATT −20 dB'})[rxGainMode];
 gain.classList.toggle('active',validGain&&rxGainMode!=='off');
 gain.setAttribute('aria-pressed',String(validGain&&rxGainMode!=='off'));
 gain.setAttribute('aria-label','Receiver front-end gain: '+gain.textContent+'; click to cycle');
}
function cycleRigRxGain(){
 const modes=['off','pre1','pre2','att'];
 const index=modes.indexOf(rxGainMode);
 if(index<0||rxControlWriting)return;
 setRigRxControl('gain_mode',modes[(index+1)%modes.length]);
}
async function pollRigRxControls(){
 if(rxControlBusy||rxControlWriting)return;
 rxControlBusy=true;const generation=rxControlGeneration;
 try{
  const state=await api('/api/rig/rx-controls');
  if(generation===rxControlGeneration&&!rxControlWriting)paintRigRxControls(state);
 }catch(e){if(generation===rxControlGeneration&&!rxControlWriting)paintRigRxControls(null);}
 finally{rxControlBusy=false;}
}
async function setRigRxControl(name,value){
 if(rxControlWriting)return;
 rxControlWriting=true;rxControlGeneration++;
 rxLevelEditing=false;
 for(const id of ['rig-rf-gain','rig-rx-gain'])$(id).disabled=true;
 try{
  const state=await api('/api/rig/rx-controls','POST',{name,value});
  rxControlWriting=false;
  paintRigRxControls(state);
  if(state.error)msg(state.error,true);
 }catch(e){rxControlWriting=false;paintRigRxControls(null);msg('Radio RX setting failed: '+e.message,true);}
 finally{rxControlWriting=false;}
}
let txControlBusy=false,txControlGeneration=0;
const txControlIds={mic_gain:'rig-mic-gain',comp_level:'rig-comp-level',comp_on:'rig-comp-on'};
function paintTxControls(state){
 for(const [name,id] of Object.entries(txControlIds)){
  const el=$(id);if(!el||!Object.prototype.hasOwnProperty.call(state,name))continue;
  const value=state[name],valid=name==='comp_on'?typeof value==='boolean':Number.isInteger(value);
  el.disabled=!valid;
  if(name==='comp_on'){
   el.classList.toggle('active',valid&&value);el.setAttribute('aria-pressed',String(valid&&value));
   el.textContent='COMP';
  }else if(el.dataset.editing!=='1'||!valid){
   if(valid)el.value=String(value);
   $(id+'-out').textContent=valid?String(value)+(name==='mic_gain'?'%':''):'—';
  }
 }
}
async function pollTxControls(){
 if(txControlBusy||voiceState.ptt||voiceLocalHeld||digitalPttOn)return;
 const generation=txControlGeneration;txControlBusy=true;
 try{const s=await api('/api/rig/tx-controls');if(generation===txControlGeneration)paintTxControls(s);}
 catch(e){if(generation===txControlGeneration)paintTxControls({mic_gain:null,comp_level:null,comp_on:null});}
 finally{txControlBusy=false;}
}
let txWriteQueue=Promise.resolve();
function setTxControl(name,value){
 ++txControlGeneration;
 txWriteQueue=txWriteQueue.catch(()=>{}).then(async()=>{
  try{paintTxControls(await api('/api/rig/tx-controls','POST',{name,value}));}
  catch(e){msg('TX setting failed: '+e.message,true);}
 });
}
const RADIO_METER_POLL_MS=250;
let meterPollBusy=false;
const NOISE_S_WINDOW_MS=60000;
let noiseSSamples=[],noiseSContext=null,noiseSTxUntil=0;
function formatSReading(s,over=0){
 return Math.max(0,Math.min(9,Math.round(s*2)/2)).toFixed(1)+(over>0?' +'+Math.round(over)+' dB':'');
}
function noiseSReading(m,now,context){
 if(context!==noiseSContext){noiseSSamples=[];noiseSContext=context;}
 noiseSSamples=noiseSSamples.filter(x=>x.at>now-NOISE_S_WINDOW_MS);
 if(m?.tx===true)noiseSTxUntil=now+500;
 if(m?.tx===false&&now>=noiseSTxUntil&&Number.isFinite(m.s)){
  const s=Math.max(0,Math.min(9,m.s)),over=s===9&&Number.isFinite(m.over_s9)?Math.max(0,m.over_s9):0;
  noiseSSamples.push({at:now,s,over});
 }
 if(!noiseSSamples.length)return '—';
 const sorted=noiseSSamples.slice().sort((a,b)=>a.s-b.s||a.over-b.over);
 const floor=sorted[Math.floor(.05*(sorted.length-1))];
 return formatSReading(floor.s,floor.over);
}
function paintRadioMeters(m){
 if(typeof m?.tx==='boolean'){
  const before=txDisplayActive();radioDisplayTx=m.tx;radioDisplayTxAt=performance.now();
  if(before!==txDisplayActive()||displayWasTx!==txDisplayActive())drawSpectrum();
 }
 // Retain the last genuine TX sample until the two-second peak expires.
 if(m?.source==='ci-v'&&m.tx===true&&Number.isFinite(m.swr))syncSwr(m.swr);
 const el=$('rig-meter'),noise=$('rig-noise-meter'),alc=$('voice-alc'),comp=$('voice-comp');
 if(noise){const context=JSON.stringify([live.radioOwner||'civ',live.rigHz,rxGainMode]);noise.textContent=noiseSReading(m,performance.now(),context);}
 if(el){
  if(m?.tx===true)el.textContent='—';
  else if(Number.isFinite(m?.s)){
   el.textContent=formatSReading(m.s,m.over_s9);
  }else if(m?.sunits!=null&&String(m.sunits).trim()!==''){
   const value=String(m.sunits).trim();
   el.textContent=value.replace(/^S\s*:?\s*/i,'');
  }else el.textContent='—';
 }
 if(alc){const valid=m?.tx===true&&Number.isFinite(m.alc_pct);alc.textContent=valid?m.alc_pct+'%':'—';alc.classList.toggle('alc-high',valid&&m.alc_pct>50);}
 if(comp)comp.textContent=m?.tx===true&&Number.isFinite(m.comp_db)?m.comp_db.toFixed(1)+' dB':'—';
}
async function pollMeter(){
 const traceSession=live.neuralStream,traceStart=performance.now();
 try{
 if(meterPollBusy)return;
 meterPollBusy=true;
 try{paintRadioMeters(await api('/api/rig/meter'));}
 catch(e){paintRadioMeters(null);}
 finally{meterPollBusy=false;}
 }finally{if(traceSession&&!traceSession.stopped&&traceSession===live.neuralStream)recordDpdfMain(traceSession,'radio-poll',{name:'pollMeter',duration_ms:performance.now()-traceStart});}
}
async function loadRadioOwner(){
 try{const r=await api('/api/radio/owner');live.radioOwner=r.owner;updateRigOwner();}catch(e){}
}
let scopePollBusy=false;
async function pollScope(){
 if(scopePollBusy)return;
 scopePollBusy=true;
 const traceSession=live.neuralStream,traceStart=performance.now();
 try{
 try{
  const s=await api('/api/scope');
  if(s&&s.available){scopePaint(s);return;}
  // The radio stopped streaming: keep the operator's chosen view, but say so.
  scopeLive=false;
  syncWaterfallView();
 }catch(e){}
 }finally{scopePollBusy=false;if(traceSession&&!traceSession.stopped&&traceSession===live.neuralStream)recordDpdfMain(traceSession,'radio-poll',{name:'pollScope',duration_ms:performance.now()-traceStart});}
}
