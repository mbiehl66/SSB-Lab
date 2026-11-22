function preset(){for(const [k,v] of Object.entries(defs)){$(k).value=v;updateControl($(k));}
  for(const id of [...stages,'enable_bandpass']){$(id).checked=true;toggleStage($(id));}
  $('notch_manual').checked=false;$('adjacent_enable').checked=false;$('band_order').value='4';if($('solar_comb'))$('solar_comb').checked=false;if($('furnace_comb'))$('furnace_comb').checked=false;manualNotchChanged();
  $('level_match').checked=true;$('enable_gate').checked=false; for(const key of ['spectral','mask','multi'])$('chain_'+key).checked=(key==='spectral'); const list=$('chain-list'); for(const key of ['mask','spectral','multi'])list.appendChild(list.querySelector('[data-chain="'+key+'"]'));chainChanged();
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
function markCustomSuppression(){
 const level=lastPresetLevel||suppressionLevel||4;
 const [multi,mask,spec]=suppressionLadder[level-1];
 const near=(a,b)=>Math.abs(Number(a)-b)<.006;
 const onLadder=chainOrder().join(',')==='mask,spectral,multi' &&
  near($('multi_strength').value,multi)&&near($('mask_strength').value,mask)&&near($('nr').value,spec);
 if(onLadder){
  suppressionLevel=level;
  if($('suppression-label'))$('suppression-label').textContent=level+' / 10';
  if($('suppression-values'))$('suppression-values').textContent='Mask '+(mask>0?Math.round(mask*100)+'%':'OFF')+
   ' · Spectral '+Math.round(spec*100)+'% · Wiener '+(multi>0?Math.round(multi*100)+'%':'OFF');
 }else{
  suppressionLevel=0;
  if($('suppression-label'))$('suppression-label').textContent='Custom';
  if($('suppression-values'))$('suppression-values').textContent='Custom strengths or sequence · stepping resumes from last preset';
 }
 updateSuppressionButtons();
}
function applySuppressionLevel(level,quiet=false){
 if(!Number.isInteger(level)||level<1||level>10)throw Error('Level must be from 1 to 10');
 applyingSuppression=true;
 const [multi,mask,spec]=suppressionLadder[level-1];
 const list=$('chain-list');
 for(const key of ['mask','spectral','multi'])list.appendChild(list.querySelector('[data-chain="'+key+'"]'));
 for(const [key,value] of Object.entries({multi,mask,spectral:spec}))$('chain_'+key).checked=(value>0);
 for(const [id,value] of Object.entries({multi_strength:multi,mask_strength:mask,nr:spec})){
   $(id).value=value; updateControl($(id));
 }
 $('enable_nr').checked=true;toggleStage($('enable_nr'));
 $('level_match').checked=true;
 chainChanged();
 suppressionLevel=level;
 lastPresetLevel=level;
 $('suppression-label').textContent=level+' / 10';
 updateSuppressionButtons();
 $('suppression-values').textContent='Mask '+(mask>0?Math.round(mask*100)+'%':'OFF')+' · Spectral '+Math.round(spec*100)+'% · Wiener '+(multi>0?Math.round(multi*100)+'%':'OFF');
 applyingSuppression=false;
 sendLiveSettings();
}
function stepSuppressionLevel(direction){
 if(remoteCommand({type:'suppress',delta:direction}))return;
 const base=suppressionLevel||lastPresetLevel;
 const target=Math.max(1,Math.min(10,base+direction));
 if(target!==base)applySuppressionLevel(target);
}
function loadP05ListeningPreset(){
 // Explicit listening preference at +5 dB SNR, not an automated SNR estimate.
 applyingSuppression=true;
 const list=$('chain-list');
 for(const stage of ['multi','mask','spectral'])list.appendChild(list.querySelector('[data-chain="'+stage+'"]'));
 for(const [key,val] of Object.entries({multi:.05,mask:.30,spectral:.65}))$('chain_'+key).checked=true;
 for(const [id,val] of Object.entries({multi_strength:.05,mask_strength:.30,nr:.65})){$(id).value=val;updateControl($(id));}
 $('enable_nr').checked=true;toggleStage($('enable_nr'));
 $('enable_gate').checked=false;syncGateProfile();$('level_match').checked=true;
 chainChanged();suppressionLevel=0;
 $('suppression-label').textContent='+5 dB listening';
 $('suppression-values').textContent='Wiener 5% → mask 30% → spectral 65% (listener-selected)';
 applyingSuppression=false;updateSuppressionButtons();sendLiveSettings();
 msg('Applied the +5 dB listening preset: W5 → T30 → S65.');
}
function loadWeakPreset(){applySuppressionLevel(4);}
applySuppressionLevel(4,true);
function saveUserPreset(){
 try{
  const state={order:chainOrder(),options:options()};
  localStorage.setItem('ssb_user_preset_v39',JSON.stringify(state));
  msg('Settings saved in this browser.');
 }catch(e){msg('Could not save preset: '+e.message,true);}
}
function applyPreset(v,quiet){
 if(!v||!v.options)throw Error('No saved preset in this browser');
 for(const [key,enabled] of Object.entries(v.options.chain_enabled||{})){if($('chain_'+key))$('chain_'+key).checked=!!enabled;}
 for(const [key,val] of Object.entries(v.options)){
  if(!$(key))continue;
  if($(key).type==='checkbox')$(key).checked=!!val;
  else if($(key).type==='range'){$(key).value=val;updateControl($(key));}
  else if($(key).tagName==='SELECT')$(key).value=val;
 }
 for(const key of v.order||[]){const row=$('chain-list').querySelector('[data-chain="'+key+'"]');if(row)$('chain-list').appendChild(row);}
 for(const id of [...stages,'enable_bandpass'])toggleStage($(id));
 chainChanged();
 // Restore the level label too. A saved session stores the ladder level even
 // when the strengths were customized, so only claim a level when the chain
 // still matches that ladder; otherwise the accurate label is Custom.
 const level=Number(v.options?.suppression_level);
 const [multi,mask,spec]=level>=1&&level<=10?suppressionLadder[level-1]:[NaN,NaN,NaN];
 const near=(a,b)=>Math.abs(Number(a)-b)<.006;
 if(Number.isInteger(level)&&level>=1&&level<=10 &&
    chainOrder().join(',')==='mask,spectral,multi' &&
    near($('multi_strength').value,multi)&&near($('mask_strength').value,mask)&&near($('nr').value,spec)){
  suppressionLevel=level;lastPresetLevel=level;
  $('suppression-label').textContent=level+' / 10';
  $('suppression-values').textContent='Mask '+(mask>0?Math.round(mask*100)+'%':'OFF')+' · Spectral '+Math.round(spec*100)+'% · Wiener '+(multi>0?Math.round(multi*100)+'%':'OFF');
  updateSuppressionButtons();
 }else markCustomSuppression();
 if(!quiet)msg('Restored your saved settings.');
}
function loadUserPreset(){
 try{applyPreset(JSON.parse(localStorage.getItem('ssb_user_preset_v39')||'null'),false);}
 catch(e){msg('Restore failed: '+e.message,true);}
}
/* The chain the operator last left in place, so a reload restarts the live
   input with those settings instead of factory defaults. */
const SESSION_STATE_KEY='ssb_session_state_v1';
let sessionSaveTimer=null;
function snapshotSession(){
 try{localStorage.setItem(SESSION_STATE_KEY,JSON.stringify({order:chainOrder(),options:options()}));}catch(e){}
}
function scheduleSessionSave(){
 if(sessionSaveTimer)return;
 sessionSaveTimer=setTimeout(()=>{sessionSaveTimer=null;snapshotSession();},400);
}
document.addEventListener('input',scheduleSessionSave,true);
document.addEventListener('change',scheduleSessionSave,true);
window.addEventListener('pagehide',snapshotSession);
let currentFileName='', currentLiveLabel='';
