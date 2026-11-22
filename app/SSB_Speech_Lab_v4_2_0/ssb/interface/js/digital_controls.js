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
 g.value=String(value);updateControl(g);postOutputSettings();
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
 // DPDFNet default is 95% neural / 5% filtered original: measured best across
 // -10..+5 dB SNR (insertion-weighted ASR WER, speaker-disjoint clips); 100%
 // over-suppresses and 85% leaves audible residual. Never override the
 // operator's deliberate blend selection.
 if(!neuralWetManual){$('neural-wet').value=engine==='dpdfnet'?'95':'100';neuralSettings();}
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
