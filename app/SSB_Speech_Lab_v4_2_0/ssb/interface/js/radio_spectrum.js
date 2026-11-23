let rigLastValidAt=0;
function updateRigBar(hz){
 const el=$('rig-band');if(!el)return;
 el.hidden=false;
 $('rig-band-track').hidden=false;
 if(!Number.isFinite(hz)){
  live.rigBand=null;live.rigBandView=null;live.rigHz=null;
  live.rigBandName='';
  setText('scope-freq','—');
  setText('rig-band-name','flrig not connected');
  setText('rig-freq','—');
  setText('rig-band-range','enable XML-RPC (port 12345) in flrig');
  $('rig-band-zone').style.width='0';
  $('rig-band-tick').style.width='0';
  $('rig-band-tick').style.left='0';
  const off=$('rig-band-cursor');if(off)off.style.left='0';
  markBandButton(null);
  syncTuneArrows();
  scopeCursorDraw();
  return;
 }
 live.rigHz=hz;
 syncTuneArrows();
 applyIfSideband();
 const b=rigBandFor(hz);
 setText('rig-freq',fmtMhz(hz)+' MHz');
 setText('scope-freq',fmtMhz(hz)+' MHz');
 if(!b){
  live.rigBandName='';live.rigBandView=null;
  setText('rig-band-name','Out of band');setText('rig-band-range','');
  $('rig-band-zone').style.width='0';$('rig-band-tick').style.left='0';
  const off=$('rig-band-cursor');if(off)off.style.left='0';
  markBandButton(null);
  scopeCursorDraw();
  return;
 }
 // The slider and the band scope use the same viewport for this band and mode,
 // so their two blue cursors sit at the same relative position.
 const view=bandViewFor(b,appMode);
 const frac=Math.max(0,Math.min(1,(hz-view.lo)/(view.hi-view.lo)));
 const wPct=Math.max(0.5,Math.min(100,(3000/(view.hi-view.lo))*100));
 const left=Math.max(0,Math.min(100-wPct,frac*100-wPct/2));
 live.rigBand=b;
 live.rigBandView=view;
 live.rigBandName=b.name;
 setText('rig-band-name',b.name);
 setText('rig-band-range',(view.lo/1e6).toFixed(3)+'–'+(view.hi/1e6).toFixed(3)+' MHz');
 $('rig-band-zone').style.width='100%';
 $('rig-band-tick').style.width=wPct+'%';
 $('rig-band-tick').style.left=left+'%';
 const cur=$('rig-band-cursor');if(cur)cur.style.left=(frac*100).toFixed(3)+'%';
 markBandButton(b.name);
 scopeCursorDraw();
}
/* The radio's scope stays in its own centre mode: switching it to a fixed
   window stopped the IC-7300 sweep from following the VFO, so the band scope
   looked dead. The slider keeps its 10 m viewport; the axis always reports the
   span the radio is really sweeping. */
/* Rebuild the band controls after a mode change so the 10 m bounds switch
   between the SSB and digital windows immediately. */
function refreshBandControls(){
 buildBandButtons();
 updateRigBar(live.rigHz);
 syncTuneArrows();
 if(typeof drawSpectrum==='function')drawSpectrum();
}
function syncTuneArrows(){
 // A missing CAT poll briefly does not revoke the operator's last frequency.
 // After sustained loss, disable tuning while preserving the readout.
 const on=Number.isFinite(live.rigHz)&&(!rigLastValidAt||Date.now()-rigLastValidAt<10000);
 for(const id of ['tune-down','tune-up','tune-down-fast','tune-up-fast']){const b=$(id);if(b)b.disabled=!on;}
}
// The scope arrows tune in 100 Hz steps (0.1 kHz). CI-V accepts a 1 Hz
// frequency even when the radio's dial step is 1 kHz, so do not quantize here.
function tuneRigBy(deltaHz){
 if(!Number.isFinite(live.rigHz)){msg('Radio frequency not available yet.',true);return;}
 const hz=Math.round((live.rigHz+deltaHz)/100)*100;
 if(hz===live.rigHz)return;
 updateRigBar(hz);
 api('/api/rig/set','POST',{hz})
  .catch(e=>{msg('Tune failed: '+e.message,true);pollRig();});
}
/* Held fast tuning: one step on press, then one step every 500 ms. Both modes
   step 1 kHz, which is the IC-7300's dial step, so holding an arrow walks the
   band without overshooting a signal. Release, cancel and page-hide stop it. */
let tuneFastTimer=null;
function tuneFastStep(){return 1000;}
function tuneFastStart(sign,event){
 if(event){
  event.preventDefault();
  try{event.currentTarget.setPointerCapture(event.pointerId);}catch(e){}
 }
 tuneFastStop();
 tuneRigBy(sign*tuneFastStep());
 tuneFastTimer=setInterval(()=>tuneRigBy(sign*tuneFastStep()),500);
}
function tuneFastStop(){if(tuneFastTimer){clearInterval(tuneFastTimer);tuneFastTimer=null;}}
window.addEventListener('pointerup',tuneFastStop);
window.addEventListener('pointercancel',tuneFastStop);
window.addEventListener('pagehide',tuneFastStop);
const SWITCHABLE_BANDS=['80 m','60 m','40 m','30 m','20 m','17 m','15 m','12 m','10 m'];
function markBandButton(name){
 for(const btn of document.querySelectorAll('#rig-band-buttons button'))btn.classList.toggle('active',btn.dataset.band===name);
}
function buildBandButtons(){
 const box=$('rig-band-buttons');if(!box)return;
 box.textContent='';
 for(const name of SWITCHABLE_BANDS){
  const b=RIG_BANDS.find(x=>x.name===name);if(!b)continue;
  const btn=document.createElement('button');
  const view=bandViewFor(b,appMode);
  btn.type='button';btn.textContent=name.replace(' m','');btn.dataset.band=name;
  btn.title='Tune '+name+' ('+(view.lo/1e6).toFixed(3)+'–'+(view.hi/1e6).toFixed(3)+' MHz)';
  btn.addEventListener('click',()=>rigBandSelect(name));
  box.appendChild(btn);
 }
 // One equal column per button, spanning the full width of the band slider.
 box.style.gridTemplateColumns='repeat('+box.children.length+',minmax(0,1fr))';
 markBandButton(live.rigBand?live.rigBand.name:null);
}
async function waitForRig(ms){
 const deadline=Date.now()+ms;
 while(Date.now()<deadline){
  const r=await api('/api/rig').catch(()=>null);
  if(r&&r.available)return true;
  await new Promise(res=>setTimeout(res,400));
 }
 return false;
}
// Ham convention: LSB below 10 MHz (40 m and lower), USB at 30 m and up.
// Digital modes use USB on every band.
function sidebandForFrequency(hz,digital){
 return (digital||hz>=10e6)?'usb':'lsb';
}
// Serialize potentially overlapping mode commands from rapid SSB/Digital clicks.
let rigModeTail=Promise.resolve();
async function applyRadioSideband(hz){
 // Digital always issues USB even before the first successful VFO poll.
 if(!Number.isFinite(hz)&&appMode!=='digital')return null;
 const mode=appMode==='digital'?'usb':effectiveIfSide();
 const task=rigModeTail.catch(()=>{}).then(async()=>{
  if(mode!==(appMode==='digital'?'usb':effectiveIfSide()))return null;
  try{
   await api('/api/rig/mode','POST',{mode});
   return mode;
  }catch(e){
   msg('Radio mode change failed: '+e.message,true);
   return null;
  }
 });
 rigModeTail=task;
 return task;
}
async function rigBandSelect(name){
 const b=RIG_BANDS.find(x=>x.name===name);if(!b)return;
 // Midpoint of the displayed viewport, rounded to 1 kHz.
 const view=bandViewFor(b,appMode);
 const hz=Math.round((view.lo+view.hi)/2000)*1000;
 msg('Tuning '+name+'…');
 try{
  await api('/api/rig/ensure','POST',{}).catch(()=>{});
  if(!(await waitForRig(8000)))throw Error('The radio is not answering; start flrig or connect CI-V');
  await api('/api/rig/set','POST',{hz:hz});
  const mode=await applyRadioSideband(hz);
  updateRigBar(hz);
  msg('Tuned '+name+' to '+(hz/1e6).toFixed(4)+' MHz'+(mode?' · '+mode.toUpperCase():'')+'.');
 }catch(e){msg('Band switch failed: '+e.message,true);}
}
let rigLastSend=0;
// The band slider tunes in 1 kHz steps for SSB and 200 Hz for digital modes.
// The IC-7300's current tuning step is 1 kHz, so requesting 500 Hz left the
// tick between the radio's real steps; snap SSB drags to full kHz instead.
function rigStepHz(){return appMode==='digital'?200:1000;}
function quantizeRigFrequency(hz){const step=rigStepHz();return Math.round(hz/step)*step;}
function setRigFrequency(hz){
 api('/api/rig/set','POST',{hz:quantizeRigFrequency(hz)})
  .catch(e=>{msg('Tune failed: '+e.message,true);pollRig();});
}
function rigDragTo(e){
 const view=live.rigBandView;if(!view)return;
 const r=$('rig-band-track').getBoundingClientRect();
 const frac=Math.max(0,Math.min(1,(e.clientX-r.left)/r.width));
 const hz=quantizeRigFrequency(view.lo+frac*(view.hi-view.lo));
 if(hz===live.rigHz)return;
 updateRigBar(hz);
 const now=Date.now();
 if(now-rigLastSend>120){rigLastSend=now;setRigFrequency(hz);}
}
function rigDragStart(e){
 // One drag at a time: a lost pointerup must never leave a listener that keeps
 // retuning the radio as the mouse moves.
 if(!live.rigBandView||live.rigDragging)return;
 e.preventDefault();
 live.rigDragging=true;
 try{$('rig-band-track').setPointerCapture(e.pointerId);}catch(err){}
 rigDragTo(e);
 const move=ev=>rigDragTo(ev);
 const up=ev=>{
  live.rigDragging=false;
  window.removeEventListener('pointermove',move);
  window.removeEventListener('pointerup',up);
  window.removeEventListener('pointercancel',up);
  rigDragTo(ev);setRigFrequency(live.rigHz||0);
 };
 window.addEventListener('pointermove',move);
 window.addEventListener('pointerup',up);
 window.addEventListener('pointercancel',up);
}
let rigPollBusy=false;
let digitalUsbCheckAt=0;
let digitalUsbConfirmHz=null;
async function verifyDigitalUsb(hz){
 if(appMode!=='digital')return;
 const now=Date.now();
 const changed=Number.isFinite(hz)&&hz!==digitalUsbConfirmHz;
 if(!changed&&now-digitalUsbCheckAt<8000)return;
 // Limit repeated CAT mode queries while allowing retuning on low bands.
 digitalUsbCheckAt=now;digitalUsbConfirmHz=hz;
 try{
  const result=await api('/api/rig/mode');
  if(appMode==='digital'&&String(result?.mode||'').trim().toLowerCase()!=='usb')
   await applyRadioSideband(hz);
 }catch(e){
  // Radio absent: the worklet remains USB. Retry after the check interval.
 }
}
async function pollRig(){
 // /api/rig can take longer than the polling interval on a busy CI-V bus.
 // Never stack polls or allow stale responses to overwrite a newer reading.
 if(rigPollBusy)return;
 rigPollBusy=true;
 try{
  const r=await api('/api/rig');

  if(r&&Number.isFinite(r.hz)){

   rigLastValidAt=Date.now();updateRigBar(r.hz);
   if(appMode==='digital')await verifyDigitalUsb(r.hz);

  }else if(!Number.isFinite(live.rigHz)){

   updateRigBar(null);

  }else{

   // Preserve the last confirmed value during a missing VFO reply.

   syncTuneArrows();

  }
  if(Number.isFinite(r&&r.power)){
   const el=$('voice-power');
   if(el&&document.activeElement!==el){el.value=r.power;}
   if($('voice-power-out'))$('voice-power-out').textContent=Math.round(r.power)+'%';
  }
  if(typeof r?.tuner==='number')syncTunerButton(r.tuner!==0);
  if(Number.isFinite(r?.swr))syncSwr(r.swr);
 }catch(e){}
 finally{rigPollBusy=false;}
}
