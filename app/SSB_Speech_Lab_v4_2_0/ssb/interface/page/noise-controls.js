function solarMarginChanged(){const m=Number($('solar-margin').value);$('solar-margin-out').textContent=m+' Hz';live.solarTracker.marginHz=m;}
// Solar notches are applied through the interference-suppression stage, so the
// tracker follows it: off with suppression off, on whenever suppression is on.
function combEnabled(){return !!($('solar_comb')?.checked||$('furnace_comb')?.checked);}
function syncSolarCombWithNotch(){
 for(const id of ['solar_comb','furnace_comb']){const cb=$(id);if(cb)cb.disabled=false;}
 if(window.__ssbLiveReady){if(!$('enable_notch').checked){live.tracks=[];live.generalNotches=[];}applyCombNotches();}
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
  else if(el.id==='enable_gate'){syncGateProfile();}
  else {let group=el.closest('.controlgroup');if(group)group.classList.toggle('stage-off',!el.checked);const sp=el.parentElement?.querySelector('span');if(sp)sp.textContent=el.checked?'On':'Off';}
  if(el.id==='enable_notch')syncSolarCombWithNotch();
  if(apply && typeof sendLiveSettings==='function')sendLiveSettings();
  if(apply && typeof syncQuickSwitches==='function')syncQuickSwitches();
}
function quickToggle(id){
  if(remoteCommand({type:'toggle',id}))return;
  const el=$(id);if(!el)return;
  el.checked=!el.checked;
  if(id==='solar_comb')solarCombChanged();else if(id==='furnace_comb')furnaceCombChanged();else toggleStage(el);
  syncQuickSwitches();
}
function updateSuppressionSummary(solarText,furnaceText){
  const b=$('enable_blanker')?.checked,n=$('enable_notch')?.checked,sc=$('solar_comb')?.checked,fc=$('furnace_comb')?.checked;
  const mode=$('blanker-mode')?.value==='v3'?'adaptive v3':'classic';
  const parts=[b?'Blanking '+mode:'Blanking off',n?'Notch on':'Notch off',!sc?'Solar off':(solarText||'Solar learning'),!fc?'Furnace off':(furnaceText||'Furnace learning')];
  const el=$('suppression-summary');if(el)el.textContent=parts.join(' · ');
}
function syncQuickSwitches(){
  for(const [btn,id] of [['quick-blanker','enable_blanker']]){
    const b=$(btn),el=$(id);if(!b||!el)continue;
    b.setAttribute('aria-pressed',String(el.checked));
    const s=b.querySelector('.switch-state');if(s)s.textContent=el.checked?'On':'Off';
  }
  for(const [btn,id] of [['quick-solar','solar_comb'],['quick-furnace','furnace_comb']]){
    const b=$(btn),el=$(id);if(!b||!el)continue;
    b.setAttribute('aria-pressed',String(el.checked));
  }
  const gen=$('quick-general');if(gen)gen.setAttribute('aria-pressed',String(!!$('enable_notch')?.checked));
  const cluster=$('interference-cluster');if(cluster)cluster.classList.toggle('on',$('enable_notch')?.checked||combEnabled());
  updateSuppressionSummary();
}
function preset(){for(const [k,v] of Object.entries(defs)){$(k).value=v;updateControl($(k));}
  for(const id of [...stages,'enable_bandpass']){$(id).checked=true;toggleStage($(id));}
  $('notch_manual').checked=false;$('adjacent_enable').checked=false;$('band_order').value='4';if($('solar_comb'))$('solar_comb').checked=false;if($('furnace_comb'))$('furnace_comb').checked=false;manualNotchChanged();
  $('level_match').checked=true;$('enable_gate').checked=false;applySuppressionLevel(3,true,false);chainChanged();
  if(typeof sendLiveSettings==='function')sendLiveSettings();}
preset();
function updateSuppressionButtons(){
 const base=suppressionLevel||lastPresetLevel;
 $('suppression-less').disabled=base<=1;
 $('suppression-more').disabled=base>=10;
 $('suppression-less').title=base>1?'Go to level '+(base-1):'Minimum suppression reached';
 $('suppression-more').title=base<10?'Go to level '+(base+1):'Maximum suppression reached';
}
/* Called whenever a strength slider is written, including by the remote-state
   mirror. If the chain still equals the last ladder level, label that level
   again instead of claiming "Custom": re-applying the same values is not a
   user edit. */
function cfProfile(){return 'spectral';}
function syncCfButtons(){}
function applyCfProfile(p){if(p==='spectral')applySuppressionLevel(7);else if(p==='mask')applySuppressionLevel(3);}
function markCustomSuppression(){
 const level=Math.max(1,Math.min(10,Math.round(Number($('cf-spectral-level')?.value)||3)));
 suppressionLevel=lastPresetLevel=level;
 if($('suppression-label'))$('suppression-label').textContent=level+' / 10';
 if($('suppression-values'))$('suppression-values').textContent='Soft spectral mask · level '+level+' / 10';
 updateSuppressionButtons();
}
function applySuppressionLevel(level,quiet=false,send=true){
 if(!Number.isFinite(Number(level)))throw Error('Level must be from 1 to 10');
 level=Math.max(1,Math.min(10,Math.round(Number(level))));
 applyingSuppression=true;
 $('cf-spectral-level').value=String(level);
 $('cf-spectral-level-out').textContent=level+' / 10';
 $('nr').value=String(spectralStrengthForLevel(level));
 $('nr_out').textContent=Math.round(spectralStrengthForLevel(level)*100)+'%';
 for(const [key,value] of Object.entries({spectral:true,mask:false,multi:false}))$('chain_'+key).checked=value;
 $('enable_nr').checked=true;$('level_match').checked=true;
 suppressionLevel=lastPresetLevel=level;
 $('suppression-label').textContent=level+' / 10';
 $('suppression-values').textContent='Soft spectral mask · level '+level+' / 10';
 syncChainVisuals();updateSuppressionButtons();
 applyingSuppression=false;
 if(send)sendLiveSettings();
}
function resetConventionalSettings(){
 $('mvdr_candidate').checked=false;
 $('adaptive_wide_noise').checked=false;
 applySuppressionLevel(3);
}
function stepSuppressionLevel(direction){
 if(remoteCommand({type:'suppress',delta:direction}))return;
 const base=suppressionLevel||lastPresetLevel||3;
 applySuppressionLevel(Math.max(1,Math.min(10,base+direction)));
}
function loadP05ListeningPreset(){applySuppressionLevel(7);}
function loadWeakPreset(){applySuppressionLevel(3);}
applySuppressionLevel(3,true,false);
function saveUserPreset(){
 try{
  const state={rxGainVersion:1,order:chainOrder(),options:options()};
  localStorage.setItem('ssb_user_preset_v39',JSON.stringify(state));
  msg('Settings saved in this browser.');
 }catch(e){msg('Could not save preset: '+e.message,true);}
}
function applyPreset(v,quiet){
 if(!v||!v.options)throw Error('No saved preset in this browser');
 for(const [key,enabled] of Object.entries(v.options.chain_enabled||{})){if($('chain_'+key))$('chain_'+key).checked=!!enabled;}
 for(const [key,val] of Object.entries(v.options)){
  if(key==='gain'&&v.rxGainVersion!==1){$('gain').value=String(10**(.3));syncRxVolume();continue;}
  if(!$(key))continue;
  if($(key).type==='checkbox')$(key).checked=!!val;
  else if($(key).type==='range'){$(key).value=val;updateControl($(key));}
  else if($(key).tagName==='SELECT')$(key).value=val;
 }
 for(const key of v.order||[]){const row=$('chain-list').querySelector('[data-chain="'+key+'"]');if(row)$('chain-list').appendChild(row);}
 for(const id of [...stages,'enable_bandpass'])toggleStage($(id));
 chainChanged();
 const savedLevel=Number(v.options?.cf_spectral_level??v.options?.suppression_level);
 applySuppressionLevel(Number.isInteger(savedLevel)&&savedLevel>=1&&savedLevel<=10?savedLevel:3,true,false);
 if(!quiet)msg('Restored your saved settings.');
}
function loadUserPreset(){
 try{applyPreset(JSON.parse(localStorage.getItem('ssb_user_preset_v39')||'null'),false);}
 catch(e){msg('Restore failed: '+e.message,true);}
}
