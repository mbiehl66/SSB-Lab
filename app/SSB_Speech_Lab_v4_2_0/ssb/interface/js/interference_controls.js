function solarMarginChanged(){const m=Number($('solar-margin').value);$('solar-margin-out').textContent=m+' Hz';live.solarTracker.marginHz=m;}
// Solar notches are applied through the interference-suppression stage, so the
// tracker follows it: off with suppression off, on whenever suppression is on.
function combEnabled(){return !!($('solar_comb')?.checked||$('furnace_comb')?.checked);}
function syncSolarCombWithNotch(){
 const on=$('enable_notch').checked,solar=$('solar_comb'),furnace=$('furnace_comb');
 for(const cb of [solar,furnace]){
  if(!cb)continue;
  cb.disabled=!on;
  if(!on&&cb.checked){cb.checked=false;if(cb===solar)solarCombChanged();else furnaceCombChanged();}
 }
}
function solarCombChanged(){
 if(live.solarTracker)live.solarTracker.reset();live.solarLog=[];live.solarLastLog=-1;
 live.tracks=[];live.solarNotches=[];live.solarStatus=$('solar_comb').checked?'Learning stable interference lines':'Solar comb mode off';
 applyCombNotches();
 $('solar-comb-status').textContent=$('solar_comb').checked?'Learning stable interference lines (allow several seconds)':'Solar comb mode off';
 sendLiveSettings();drawSpectrum();
 if(typeof syncQuickSwitches==='function')syncQuickSwitches();
}
function furnaceCombChanged(){
 if($('furnace_comb').checked&&!$('enable_notch').checked){$('enable_notch').checked=true;toggleStage($('enable_notch'));}
 if(live.furnaceTracker)live.furnaceTracker.reset();
 live.furnaceNotches=[];live.furnaceStatus=$('furnace_comb').checked?'Learning furnace lines':'Furnace comb mode off';
 applyCombNotches();syncFurnaceTimer();
 $('furnace-comb-status').textContent=$('furnace_comb').checked?'Learning furnace lines (allow a few seconds)':'Furnace comb mode off';
 sendLiveSettings();drawSpectrum();
 if(typeof syncQuickSwitches==='function')syncQuickSwitches();
}
function manualNotchChanged(){
 const manual=$('notch_manual').checked;
 $('notch-extra').classList.toggle('hidden',!manual);
 $('notch-status').textContent=manual?'Manual notch at '+(Number($('notch_frequency').value)/1000).toFixed(2)+' kHz':'Automatic: tracking persistent spectral peaks (frequency, width and depth)';
 syncFurnaceTimer();
 sendLiveSettings();drawSpectrum();
}
const stages=['enable_blanker','enable_notch','enable_nr'];
function toggleStage(el,apply=true){
  if(el.id==='enable_bandpass'){const g=$('bandpass-group');if(g)g.classList.toggle('stage-off',!el.checked);drawSpectrum();}
  else {let group=el.closest('.controlgroup');if(group)group.classList.toggle('stage-off',!el.checked);const sp=el.parentElement?.querySelector('span');if(sp)sp.textContent=el.checked?'On':'Off';}
  if(el.id==='enable_notch')syncSolarCombWithNotch();
  if(apply && typeof sendLiveSettings==='function')sendLiveSettings();
  if(apply && typeof syncQuickSwitches==='function')syncQuickSwitches();
}
function quickToggle(id){
  if(remoteCommand({type:'toggle',id}))return;
  const el=$(id);if(!el)return;
  el.checked=!el.checked;
  // Comb filters are applied through the interference stage, so keep them in step.
  if((id==='solar_comb'||id==='furnace_comb')&&el.checked&&!$('enable_notch').checked){$('enable_notch').checked=true;toggleStage($('enable_notch'));}
  if(id==='enable_notch'&&!el.checked){
    for(const cb of [$('solar_comb'),$('furnace_comb')])if(cb&&cb.checked){cb.checked=false;if(cb.id==='solar_comb')solarCombChanged();else furnaceCombChanged();}
  }
  if(id==='solar_comb')solarCombChanged();else if(id==='furnace_comb')furnaceCombChanged();else toggleStage(el);
  syncQuickSwitches();
}
function updateSuppressionSummary(solarText,furnaceText){
  const b=$('enable_blanker')?.checked,n=$('enable_notch')?.checked,sc=$('solar_comb')?.checked,fc=$('furnace_comb')?.checked;
  const mode=$('blanker-mode')?.value==='v3'?'adaptive v3':'classic';
  const parts=[b?'Blanking '+mode:'Blanking off',n?'Interference on':'Interference off',!sc?'Solar off':(solarText||'Solar learning'),!fc?'Furnace off':(furnaceText||'Furnace learning')];
  const el=$('suppression-summary');if(el)el.textContent=parts.join(' · ');
}
function syncQuickSwitches(){
  for(const [btn,id] of [['quick-blanker','enable_blanker'],['quick-notch','enable_notch']]){
    const b=$(btn),el=$(id);if(!b||!el)continue;
    b.setAttribute('aria-pressed',String(el.checked));
    const s=b.querySelector('.switch-state');if(s)s.textContent=el.checked?'On':'Off';
  }
  for(const [btn,id] of [['quick-solar','solar_comb'],['quick-furnace','furnace_comb']]){
    const b=$(btn),el=$(id);if(!b||!el)continue;
    b.setAttribute('aria-pressed',String(el.checked));
  }
  const gen=$('quick-general');if(gen)gen.setAttribute('aria-pressed',String(!!$('enable_notch')?.checked));
  const cluster=$('interference-cluster');if(cluster)cluster.classList.toggle('on',$('enable_notch')?.checked);
  updateSuppressionSummary();
}
