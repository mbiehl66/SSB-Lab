let appLastActive=true,appHeartbeatTimer=null;
function appInactive(){
 voiceRelease();
 api('/api/voice/stop','POST',{}).catch(()=>{});
}
async function appHeartbeat(){
 const visible=document.visibilityState==='visible';
 const focused=document.hasFocus();
 const active=visible&&focused;
 try{await api('/api/app/heartbeat','POST',{active,visible,focused});}catch(e){}
 if(!active&&appLastActive)appInactive();
 appLastActive=active;
}
async function syncAutoOff(){
 const el=$('auto-off-min');if(!el)return;
 const box=el.closest('.auto-off');if(box)box.hidden=!isLocalHost();
 if(!isLocalHost())return;
 try{const r=await api('/api/app/timeout');if(Number.isFinite(r.minutes))el.value=r.minutes;}catch(e){}
}
async function saveAutoOff(){
 const el=$('auto-off-min');if(!el)return;
 const minutes=Math.round(Number(el.value));
 if(!(minutes>=1&&minutes<=1440)){msg('Auto-off must be between 1 and 1440 minutes.',true);return;}
 try{
  const r=await api('/api/app/timeout','POST',{minutes});
  el.value=r.minutes;msg('Auto-off set to '+r.minutes+' minutes without an active window.');
 }catch(e){msg('Auto-off not set: '+e.message,true);}
}
appHeartbeatTimer=setInterval(appHeartbeat,5000);appHeartbeat();
document.addEventListener('visibilitychange',appHeartbeat);
window.addEventListener('focus',appHeartbeat);
window.addEventListener('blur',appHeartbeat);
window.addEventListener('pagehide',()=>{remoteMicUnload();try{navigator.sendBeacon('/api/voice/stop',new Blob(['{}'],{type:'application/json'}));}catch(e){}});
let digitalPttOn=false,digitalPttTimer=null;
function digitalPttState(on,error=''){
 digitalPttOn=!!on;
 const b=$('digital-tx-button'),s=$('digital-tx-status');
 if(b){b.classList.toggle('active',digitalPttOn);b.textContent=digitalPttOn?'TX ON':'TX';}
 if(s)s.textContent=error?error:(digitalPttOn?'Transmitting':'Ready');
 if(s)s.classList.toggle('error',!!error);
 clearTimeout(digitalPttTimer);
 if(digitalPttOn)digitalPttTimer=setTimeout(()=>digitalPttOff('TX stopped: 120 s limit'),120000);
}
async function digitalPttOff(reason=''){
 const note=reason==='TX stopped: 120 s limit'?reason:'';
 if(remotePage()){remoteCommand({type:'digital_ptt',on:false});digitalPttState(false,note);return;}
 try{await api('/api/digital/ptt','POST',{on:false});}catch(e){}
 digitalPttState(false,note);
}
async function digitalPttToggle(){
 if(remotePage()){
  const on=!digitalPttOn;
  remoteCommand({type:'digital_ptt',on});
  digitalPttState(on);
  return;
 }
 if(digitalPttOn){await digitalPttOff();return;}
 try{
  await api('/api/digital/ptt','POST',{on:true});
  digitalPttState(true);
 }catch(e){digitalPttState(false,'TX failed: '+e.message);}
}
function digitalVolumeChanged(value){
 const g=$('gain');if(!g)return;
 digitalOutputGain=Math.max(.2,Math.min(4,Number(value)||1));sendLiveSettings();
 const out=$('digital-tx-volume-out');if(out)out.textContent=Number(value).toFixed(1)+'×';
}
/** A compact two-column receiver desk; reparenting preserves every existing control and handler. */
let openStage=null;
function toggleControlPanel(name){
 openStage=openStage===name?null:name;
 for(const id of ['interference','noise','output']){
  const active=id===openStage;
  $('stage-panel-'+id).hidden=!active;
  $('stage-button-'+id).setAttribute('aria-expanded',String(active));
  $('stage-button-'+id).classList.toggle('active',active);
 }
}
function compactHelp(){
 // Keep help accessible in concise, readable statements (not clipped hidden essays).
 const selectors=['.workspace-top p.fine','.workspace-top .control small',
 '.expanded-stage p.fine','.expanded-stage .control small','.expanded-stage .controlgroup > small',
 '.workspace-top .controlgroup > small','.workspace-top .suppression-step small',
 '.expanded-stage .grouphead p','.workspace-top .grouphead p'];
 const nodes=document.querySelectorAll(selectors.join(','));
 nodes.forEach(el=>{
  const message=el.textContent.trim();if(message.length<=108)return;
  // Prefer the first complete sentence, retaining up to two lines of guidance.
  const sentences=message.match(/[^.!?]+[.!?]+|[^.!?]+$/g)||[message];
  let cut=sentences[0].trim();
  if(cut.length>132){cut=cut.slice(0,129).replace(/\s+\S*$/,'')+'…';}
  el.textContent=cut;
 });
}
function toggleRecordOptions(){
 const d=$('usb-capture-options');d.open=!d.open;syncRecordToggle();
}
function syncRecordToggle(){
 const open=$('usb-capture-options').open, b=$('usb-record-toggle');
 if(!b)return;
 b.setAttribute('aria-expanded',String(open)); b.textContent=open?'● Record audio ▴':'● Record audio ▾';
}
async function selectEnhancementEngine(engine){
 if(remoteCommand({type:'engine',value:engine}))return;
 if(engine==='off'){
   if(!suppressionOn())return;
   suppressionEnabled=false;
   refreshProcessingPanels();
   liveSuppressionChanged();
   return;
 }
 const wasOff=!suppressionOn();
 suppressionEnabled=true;
 const sel=$('live-engine'),opt=Array.from(sel.options).find(o=>o.value===engine);
 if(!opt || opt.disabled)return;
 if(engine===sel.value){
  refreshProcessingPanels();
  syncEngineButtons();
  if(wasOff)liveSuppressionChanged();
  return;
 }
 sel.value=engine;
 // CF and DPDF share one 95% wet default. Preserve the operator's setting
 // when switching engines; never reset the shared slider here.
 await processingEngineChanged();
}
function syncEngineButtons(){
 const off=!suppressionOn();
 for(const b of document.querySelectorAll('.engine-buttons [data-engine]')){
  const opt=Array.from($('live-engine').options).find(x=>x.value===b.dataset.engine);
  b.disabled=b.dataset.engine!=='off' && !!opt?.disabled;
  const active=b.dataset.engine==='off'?off:(!off && b.dataset.engine===$('live-engine').value);
  b.classList.toggle('active',active);b.setAttribute('aria-pressed',String(active));
 }
}
function selectBandOrder(order){
 if(remoteCommand({type:'band_order',value:order}))return;
 $('band_order').value=String(order);syncBandButtons();sendLiveSettings();drawSpectrum();
}
function toggleBandOrder(){selectBandOrder($('band_order').value==='8'?'4':'8');}
function syncBandButtons(){
 const sharp=$('band_order').value==='8';
 const ft=$('filter-type');
 if(ft){
  ft.textContent='Filter type · '+(sharp?'Sharp':'Standard');
  ft.classList.toggle('active',sharp);
  ft.setAttribute('aria-pressed',String(sharp));
 }
 // Highlight the preset that matches the current passband width. This is
 // recomputed after a drag or a cutoff change, so the selection cannot go
 // stale or disappear when the band moves.
 const digital=document.body.classList.contains('digital-mode');
 const box=$(digital?'band-presets-digital':'band-presets-ssb');
 if(!box)return;
 const width=Math.abs(Number($('band_high').value)-Number($('band_low').value));
 const lo=Number($('band_low').value),hi=Number($('band_high').value);
 for(const btn of box.querySelectorAll('button')){
  const target=Number(btn.dataset.width),blo=Number(btn.dataset.low),bhi=Number(btn.dataset.high);
  const active=(Number.isFinite(blo)&&Number.isFinite(bhi))
   ? Math.abs(lo-blo)<=10&&Math.abs(hi-bhi)<=10
   : Number.isFinite(target)&&Math.abs(width-target)<=10;
  btn.classList.toggle('primary',active);
  btn.setAttribute('aria-pressed',String(active));
 }
}
function simplifyInterference(){
 const group=$('group-02').closest('section.controlgroup');
 const advanced=document.createElement('details');advanced.className='advanced';advanced.id='interference-advanced';
 const summary=document.createElement('summary');summary.textContent='Advanced tuning and diagnostics';advanced.append(summary);
 const keep=['solar-comb-status','furnace-comb-status','solar-summary','solar-margin','notch_manual','notch-extra','adjacent_enable','adjacent_frequency','adjacent_width','notch-status'];
 for(const id of keep){const el=$(id);if(!el)continue;
  const wrapper=id==='solar-summary'?el.closest('.rowjust'):el.closest('.control');
  advanced.append(wrapper||el);
 }
 group.append(advanced);
}
function setupWorkspace(){
 const old=document.querySelector('main > .layout');
 const cols=old.querySelectorAll(':scope > .stack');
 const source=cols[0].querySelector('.source-compact'), liveSection=$('live-section');
 const voice=document.createElement('section');voice.className='panel voice-panel';voice.id='voice-panel';
 voice.innerHTML=`<div class="rowjust voice-title-row"><h2>Voice transmit</h2><label id="voice-power-control" title="Transmit RF power"><span>Power</span><input id="voice-power" type="range" min="0" max="100" step="1" value="100" oninput="powerChanged(this.value)" aria-label="Transmit RF power"><output id="voice-power-out">100%</output></label></div>
 <div class="voice-line" id="voice-primary-controls"><button type="button" id="voice-ptt" class="voice-ptt" onpointerdown="voicePttDown(event)" onpointerup="voicePttUp(event)" onpointercancel="voicePttUp(event)" onlostpointercapture="voicePttUp(event)" title="Click to latch or release; hold for momentary PTT (400 ms)">PTT</button><span class="swr-label">SWR</span><div class="swr-meter"><div class="swr-track" id="swr-track"><div id="swr-bar"></div><div class="swr-scale" aria-label="Logarithmic SWR scale, 1 to 10 or higher">${swrScaleMarkup()}</div></div></div><output id="swr-text" title="Maximum sampled SWR over the preceding 2 seconds" aria-label="Two-second peak SWR">—</output><button type="button" id="tuner-btn" onclick="toggleTuner()" aria-pressed="false" title="Start the ATU tune cycle or turn the tuner off">Tune</button></div>
 <details class="advanced" id="voice-advanced"><summary><span>Transmit settings</span><small id="voice-status" role="status">Ready</small></summary>
 <div class="voice-line voice-dual" id="tx-level-controls"><span class="voice-slider" title="Radio microphone gain (not USB MOD input level)"><label for="rig-mic-gain" class="fine">Mic Gain</label><input id="rig-mic-gain" type="range" min="0" max="100" step="1" disabled onpointerdown="this.dataset.editing='1'" onpointerup="delete this.dataset.editing" onpointercancel="delete this.dataset.editing" oninput="$('rig-mic-gain-out').textContent=this.value+'%'" onchange="delete this.dataset.editing;setTxControl('mic_gain',Number(this.value))"><output id="rig-mic-gain-out">—</output></span><span class="fine tx-meter" title="Radio ALC indication, percent of CI-V reference">ALC <output id="voice-alc">—</output></span><button type="button" id="rig-comp-on" class="mini" disabled onclick="setTxControl('comp_on',this.getAttribute('aria-pressed')!=='true')" aria-pressed="false">COMP</button><span class="voice-slider" title="Radio compressor level, 0–10"><label for="rig-comp-level" class="fine">Level</label><input id="rig-comp-level" aria-label="Compression level" type="range" min="0" max="10" step="1" disabled onpointerdown="this.dataset.editing='1'" onpointerup="delete this.dataset.editing" onpointercancel="delete this.dataset.editing" oninput="$('rig-comp-level-out').textContent=this.value" onchange="delete this.dataset.editing;setTxControl('comp_level',Number(this.value))"><output id="rig-comp-level-out">—</output></span><span class="fine tx-meter" title="Measured speech compression during TX">Comp. <output id="voice-comp">—</output></span></div>
 <div class="voice-line voice-dual"><button type="button" id="voice-vox" onclick="voiceVoxToggle()" title="Voice-operated transmit">VOX</button><span class="voice-slider"><input id="voice-vox-sensitivity" type="range" min="-60" max="-10" step="1" value="-38" oninput="voiceSensitivity(this.value)" aria-label="VOX sensitivity"><output id="voice-vox-sensitivity-out">−38 dBFS</output></span><span class="voice-mic-select"><label for="voice-input" class="sr-only">Microphone input</label><select id="voice-input" onchange="voiceInputChanged()" title="Microphone input"></select></span></div>
 </details>`;
 const digitalTx=document.createElement('section');digitalTx.className='panel voice-panel';digitalTx.id='digital-tx-panel';
 digitalTx.innerHTML=`<div class="rowjust"><h2>Data transmit</h2><small id="digital-tx-status">Ready</small></div>
 <div class="voice-line"><button type="button" id="digital-tx-button" class="digital-tx-btn" onclick="digitalPttToggle()" title="Key PTT for data transmit">TX</button><span class="fine" id="digital-tx-note">PTT via CI-V / flrig / Hamlib</span></div>
 <div class="voice-line"><label for="digital-tx-volume" class="fine">Output</label><input id="digital-tx-volume" type="range" min="0.2" max="4" step="0.1" value="1.5" oninput="digitalVolumeChanged(this.value)" aria-label="Data output volume"><output id="digital-tx-volume-out">1.5×</output></div>`;
 const receiver=$('front-end-control'), filterArea=receiver.querySelector('.control-area');
 const bandpass=$('bandpass-group'),conventional=$('conventional-control');
 const neural=$('neural-control'),finalOutput=$('final-output-control');
 const helpNotice=cols[1].querySelector('.notice');
 const top=document.createElement('div');top.id='workspace-top';top.className='workspace-top';
 const left=document.createElement('div');left.className='workspace-column';left.id='core-controls';
 const right=document.createElement('div');right.className='workspace-column';right.id='display-column';
 const display=document.createElement('section');display.className='panel display-desk';display.id='display-desk';
 // Display box: three inner boxes — graph + bandpass, band scope, indicators.
 const bandSpectrum=bandpass.querySelector('.spectrum-wrap');
 display.append(bandSpectrum);
 const upper=document.createElement('div');upper.className='display-part display-part-upper';upper.id='display-upper';
 const middle=document.createElement('div');middle.className='display-part display-part-middle';middle.id='display-middle';
 const lower=document.createElement('div');lower.className='display-part display-part-lower';lower.id='display-lower';
 const graphTitle=bandSpectrum.querySelector(':scope > .rowjust');
 // Query inside the detached wrap: getElementById cannot see it before the
 // display panel is attached to the document.
 for(const el of [graphTitle,bandSpectrum.querySelector('#spectrum'),bandSpectrum.querySelector('.spectrum-legend')])if(el)upper.append(el);
 const metersRow=bandSpectrum.querySelector('.meters-row');
 for(const row of Array.from(liveSection.querySelectorAll('.rms-meters .rms-row'))){row.classList.add('meter-cell');metersRow.append(row);}
 const rmsWrap=liveSection.querySelector('.rms-meters');if(rmsWrap)rmsWrap.remove();
 lower.append(metersRow);
 const activity=liveSection.querySelector('#rms-activity');if(activity)lower.append(activity);
 for(const sel of ['.scope-bar','#scope-wrap','#rig-band-track','#scope-axis','#wf-audio-block','#rig-band'])middle.append(bandSpectrum.querySelector(sel));
 // Bandpass box: sliders first, no heading or on/off switch. The bandpass is
 // always applied; the checkbox remains in the DOM for settings serialization.
 const bandPanel=document.createElement('section');bandPanel.className='bandpass-field';bandPanel.id='bandpass-panel';
 bandPanel.append(bandpass);
 // Band centre and the two cutoffs are used while watching the spectrum, so
 // they sit directly under the graph; the preset row follows them.
 const bandPresetRow=bandpass.querySelector('.bandpass-row');
 if(bandPresetRow)bandpass.append(bandPresetRow);
 // Interference switches stay in the left control column.
 const switches=document.createElement('section');switches.className='panel';switches.id='receiver-switches';
 switches.innerHTML=`<h2>Interference suppression</h2><div class="switch-row">
  <button type="button" class="switch" id="quick-blanker" aria-pressed="true" onclick="quickToggle('enable_blanker')"><span>Impulse blanking</span><span class="switch-state">On</span></button>
  <div class="switch-cluster" id="interference-cluster">
   <div class="notch-group-label live-label" id="notch-group-label">Notch filters</div>
   <div class="switch-checks" role="group" aria-labelledby="notch-group-label">
    <button type="button" class="switch-check" id="quick-general" aria-pressed="true" onclick="quickToggle('enable_notch')" title="Toggle general notch filtering"><span class="check-mark">✓</span><span>General</span></button>
    <button type="button" class="switch-check" id="quick-solar" aria-pressed="false" onclick="quickToggle('solar_comb')"><span class="check-mark">✓</span><span>Solar comb</span></button>
    <button type="button" class="switch-check" id="quick-furnace" aria-pressed="false" onclick="quickToggle('furnace_comb')"><span class="check-mark">✓</span><span>Furnace comb</span></button>
   </div>
  </div>
 </div><div id="suppression-summary" hidden aria-hidden="true"></div>`;
 left.append(source,voice,digitalTx,switches,liveSection,$('message-panel'));
 upper.append(bandPanel);
 bandSpectrum.append(upper,middle,lower);
 display.append(bandSpectrum);
 right.append(display);
 top.append(left,right);
 const flow=document.createElement('section');flow.id='signal-path';flow.className='signal-path';
 const name='Signal chain · advanced settings';flow.innerHTML=`<h2>${name}</h2>
 <nav class="stage-buttons" aria-label="Signal chain stages">
  <button type="button" id="stage-button-interference" onclick="toggleControlPanel('interference')" aria-expanded="false" aria-controls="stage-panel-interference"><span>Interference suppression</span><small>Blanker · tracking · adjacent reject</small></button>
  <span class="stage-arrow" aria-hidden="true">→</span>
  <button type="button" id="stage-button-noise" onclick="toggleControlPanel('noise')" aria-expanded="false" aria-controls="stage-panel-noise"><span>Noise filtering</span><small>Conventional / neural engines</small></button>
  <span class="stage-arrow" aria-hidden="true">→</span>
  <button type="button" id="stage-button-output" onclick="toggleControlPanel('output')" aria-expanded="false" aria-controls="stage-panel-output"><span>Output adjustments</span><small>Time gate · output</small></button>
 </nav>`;
 const panelHost=document.createElement('div');panelHost.id='stage-panels';
 for(const id of ['interference','noise','output']){
  const el=document.createElement('div');el.id='stage-panel-'+id;el.className='expanded-stage';el.hidden=true;panelHost.append(el);
 }
 const interference=panelHost.querySelector('#stage-panel-interference');
 for(const g of Array.from(filterArea.querySelectorAll(':scope > section.controlgroup')))interference.append(g);
 panelHost.querySelector('#stage-panel-noise').append(conventional,neural);
 panelHost.querySelector('#stage-panel-output').append(finalOutput);
 old.replaceWith(top,flow,panelHost);
 if(helpNotice){document.querySelector('main').append(helpNotice);}
 // Do not alter the processing stages; only the location and verbosity of their UI.
 compactHelp();
 // Dense text from earlier versions is replaced with actionable one-line guidance.
 const brief=(parent,selector,content)=>{const el=parent.querySelector(selector);if(el)el.textContent=content;};
 brief(liveSection,':scope > p.fine:first-of-type','Play a file or monitor live audio. Receiver filters remain active during suppression on / off A/B.');





 simplifyInterference();syncBandButtons();syncEngineButtons();syncNeuralButtons();syncQuickSwitches();

 brief(neural,'#neural-perf','Performance: idle.');
 bandBarsInit();
 drawSpectrum();
}
setupWorkspace();
// The display column is fluid: size the canvases before the first draw and on
// every container change, so nothing depends on a hardcoded remote resolution.
fitDisplayCanvases();
if(window.ResizeObserver){const observer=new ResizeObserver(()=>fitDisplayCanvases());observer.observe($('display-middle'));observer.observe($('display-upper'));}
window.addEventListener('resize',()=>fitDisplayCanvases());
setInterval(poll,800);poll();checkNeural();checkVersion();loadCredits();syncAutoOff();drawSpectrum();usbDevices();voiceDevices();voicePoll();setInterval(voicePoll,500);

