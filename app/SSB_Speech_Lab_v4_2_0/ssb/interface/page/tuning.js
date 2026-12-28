// An averaged spectrum is delivered by the local Python server after loading.
const SPECTRUM_MAX_HZ=3500;
let spectrumData=null,liveSpectrum=null,liveProcessedSpectrum=null,txAudioSpectrum=null,autoNotches=[];
let radioDisplayTx=false,radioDisplayTxAt=0,displayWasTx=false;
function txDisplayActive(){return !!txAudioSpectrum||(radioDisplayTx&&performance.now()-radioDisplayTxAt<3000);}
const RIG_BANDS=[
 {name:'160 m',lo:1.800e6,hi:2.000e6},{name:'80 m',lo:3.500e6,hi:4.000e6},
 {name:'60 m',lo:5.330e6,hi:5.405e6},{name:'40 m',lo:7.000e6,hi:7.300e6},
 {name:'30 m',lo:10.100e6,hi:10.150e6},{name:'20 m',lo:14.000e6,hi:14.350e6},
 {name:'17 m',lo:18.068e6,hi:18.168e6},{name:'15 m',lo:21.000e6,hi:21.450e6},
 {name:'12 m',lo:24.890e6,hi:24.990e6},{name:'10 m',lo:28.000e6,hi:29.000e6},
 {name:'6 m',lo:50.000e6,hi:54.000e6},{name:'2 m',lo:144.000e6,hi:148.000e6}
];
/* Slider and band-scope viewport per band. RIG_BANDS keeps the full 28-29 MHz
   for band detection; the 10 m display uses exact 500 kHz windows that match
   the radio's fixed scope edges, so the slider, the scope axis and the blue
   cursors always show the same frequencies. */
const BAND_VIEWS = {
 '10 m': {ssb:{lo:28.300e6,hi:28.800e6}, digital:{lo:28.000e6,hi:28.350e6}}
};
function bandViewFor(band, mode = appMode){
 const v = BAND_VIEWS[band?.name]?.[mode === 'digital' ? 'digital' : 'ssb'];
 return v ? {...v} : {lo:band.lo, hi:band.hi};
}
function rigBandFor(hz){
 for(const b of RIG_BANDS)if(hz>=b.lo&&hz<=b.hi)return b;
 return null;
}
// MHz with the 100 Hz digit separated: 7.1690 -> 7.169.0
function fmtMhz(hz){
 const s=(Number(hz)/1e6).toFixed(4);
 return s.slice(0,-1)+'.'+s.slice(-1);
}
// The band readout now lives in the scope caption, so these writes are optional.
function setText(id,value){const el=$(id);if(el)el.textContent=value;}
function updateRigBar(hz){
 const el=$('rig-band');if(!el)return;
 const oldHz=live.rigHz,oldBandName=live.rigBandName||rigBandFor(oldHz)?.name||'';
 const nextBand=Number.isFinite(hz)?rigBandFor(hz):null;
 if(oldBandName&&oldBandName!==nextBand?.name)rememberRadioBandSettings(oldHz);
 el.hidden=false;
 $('rig-band-track').hidden=wfView==='audio'||txDisplayActive();
 if(!Number.isFinite(hz)){
  flushRadioBandMemoryFrequency();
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
 const b=nextBand;
 setText('rig-freq',fmtMhz(hz)+' MHz');
 setText('scope-freq',fmtMhz(hz)+' MHz');
 if(!b){
  live.rigBandName='';live.rigBandView=null;live.rigBand=null;
  setText('rig-band-name','Out of band');setText('rig-band-range','');
  $('rig-band-zone').style.width='0';$('rig-band-tick').style.width='0';$('rig-band-tick').style.left='0';
  const off=$('rig-band-cursor');if(off)off.style.left='0';
  markBandButton(null);
  scopeCursorDraw();
  return;
 }
 // The slider and the band scope use the same viewport for this band and mode,
 // so their two blue cursors sit at the same relative position.
 const view=bandViewFor(b,appMode);
 live.rigBand=b;
 live.rigBandView=view;
 live.rigBandName=b.name;
 scheduleRadioBandMemoryFrequency(hz);
 setText('rig-band-name',b.name);
 setText('rig-band-range',(view.lo/1e6).toFixed(3)+'–'+(view.hi/1e6).toFixed(3)+' MHz');
 syncRigTrackGeometry();
 markBandButton(b.name);
 scopeCursorDraw();
 if(oldBandName!==b.name&&!radioBandMemoryExplicitSwitch&&!isRadioBandMemoryRestoring()&&radioBandMemoryFor(b.name)){
  restoreRadioBandContext(b.name)
   .then(()=>{if(live.rigBandName===b.name&&Number.isFinite(live.rigHz))return applyRadioSideband(live.rigHz);})
   .catch(e=>msg('Band settings restore failed: '+e.message,true));
 }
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
 const on=Number.isFinite(live.rigHz);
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
async function applyRadioSideband(hz){
 if(!Number.isFinite(hz))return null;
 const selected=$('if-sideband')?.value;
 const mode=appMode==='digital'?'usb':((selected==='usb'||selected==='lsb')?selected:sidebandForFrequency(hz,false));
 try{
  await api('/api/rig/mode','POST',{mode});
  return mode;
 }catch(e){
  msg('Radio mode change failed: '+e.message,true);
  return null;
 }
}
async function rigBandSelect(name){
 const b=RIG_BANDS.find(x=>x.name===name);if(!b)return;
 if(!beginRadioBandMemorySwitch())return;
 if(Number.isFinite(live.rigHz))rememberRadioBandSettings(live.rigHz);
 flushRadioBandMemoryFrequency();
 msg('Tuning '+name+'…');
 try{
  await api('/api/rig/ensure','POST',{}).catch(()=>{});
  if(!(await waitForRig(8000)))throw Error('The radio is not answering; start flrig or connect CI-V');
  const saved=radioBandMemoryFor(name);
  // Reuse this band's last frequency; otherwise start at the mode-specific viewport centre.
  const targetMode=saved?.mode==='digital'?'digital':saved?.mode==='ssb'?'ssb':appMode;
  const view=bandViewFor(b,targetMode);
  const savedBand=Number.isFinite(saved?.frequency)?rigBandFor(saved.frequency):null;
  const hz=savedBand?.name===name?saved.frequency:Math.round((view.lo+view.hi)/2000)*1000;
  await api('/api/rig/set','POST',{hz:hz});
  await restoreRadioBandContext(name);
  const mode=await applyRadioSideband(hz);
  updateRigBar(hz);
  rememberRadioBandSettings(hz);
  msg('Tuned '+name+' to '+(hz/1e6).toFixed(4)+' MHz'+(mode?' · '+mode.toUpperCase():'')+'.');
 }catch(e){msg('Band switch failed: '+e.message,true);}
 finally{endRadioBandMemorySwitch();}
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
async function pollRig(){
 const traceSession=live.neuralStream,traceStart=performance.now();
 try{
 if(rigPollBusy)return;
 rigPollBusy=true;
 try{
  const r=await api('/api/rig');updateRigBar(r&&Number.isFinite(r.hz)?r.hz:null);
  if(Number.isFinite(r&&r.power)){
   const el=$('voice-power');
   if(el&&document.activeElement!==el){el.value=r.power;}
   if($('voice-power-out'))$('voice-power-out').textContent=Math.round(r.power)+'%';
  }
  if(typeof r?.tuner==='number')syncTunerButton(r.tuner!==0);
  // Native SWR comes exclusively from the TX meter batch.
  if(r?.source!=='ci-v')syncSwr(r?.available?r.swr:null);
 }catch(e){}
 finally{rigPollBusy=false;}
 }finally{if(traceSession&&!traceSession.stopped&&traceSession===live.neuralStream)recordDpdfMain(traceSession,'radio-poll',{name:'pollRig',duration_ms:performance.now()-traceStart});}
}
async function updateSpectrum(){
 try{const d=await api('/api/spectrum');spectrumData=Array.isArray(d.db)?d.db.slice(0,SPECTRUM_MAX_HZ/10+1):d.db; $('spectrum-kind').textContent='Recording · mean input level (approx.)';drawSpectrum();}
 catch(e){spectrumData=null;drawSpectrum();}
}
