var usbDevicesAt=0;
/* Network monitor/bridge state: declared before any control initialisation runs,
   because preset()/drawSpectrum() execute during script evaluation. */
let lanAudio=false,shareNode=null,shareBusy=false,remoteCtx=null,remoteGain=null,remoteAbort=null,remoteOn=false,remoteMuted=false,remoteNext=0;
let hostCmdSeq=0,hostBridgeTimer=null,remoteStateTimer=null,remoteLastState=null,bandDragging=false,hostPlaying=false,applyingRemoteParams=false;
let hostClaimPending=false,hostLoop=false;
const HOST_ID=Math.random().toString(36).slice(2)+Date.now().toString(36);
const UI_BUILD=__UI_BUILD__;
function staleReload(){
 const now=Date.now(),last=Number(sessionStorage.getItem('ssbStaleReload')||0);
 if(now-last<5000)return;
 sessionStorage.setItem('ssbStaleReload',String(now));
 remoteNotice('This page is out of date; reloading…');
 setTimeout(()=>location.reload(),600);
}
let suppressionEnabled=true;
let active=false, busy=false;
let streamInfo=null;
const $=id=>document.getElementById(id);
let suppressionLevel=3;
let lastPresetLevel=3;
let applyingSuppression=false;
// Resample the IC-7300 NR 1–15 α curve onto this app's 1–10 control. α=1 is
// pass-through and α=.2 is the strongest calibrated anchor. The normalized
// complement drives the soft-mask exponent; this transfers the measured gentle
// to strong progression, not the IC-7300's internal algorithm or WER claims.
const IC7300_NR_ALPHA_15=[.95,.93214,.91429,.9,.9,.9,.85,.725,.6,.50714,.43571,.36429,.30714,.25357,.2];
function spectralStrengthForLevel(level){
 const v=Math.max(1,Math.min(10,Math.round(Number(level)||3)));
 const pos=(v-1)*14/9,lo=Math.floor(pos),hi=Math.min(14,lo+1),frac=pos-lo;
 const alpha=IC7300_NR_ALPHA_15[lo]*(1-frac)+IC7300_NR_ALPHA_15[hi]*frac;
 const calibrated=(1-alpha)/.8,position=(v-1)/9;
 // A small linear component keeps all ten controls distinct across plateaus
 // in the IC-7300 profile while retaining its light-to-strong curve.
 return Math.max(0,Math.min(1,.8*calibrated+.2*position));
}
const defs={band_low:80,band_high:3000,adjacent_frequency:3100,adjacent_width:300,notch_frequency:1200,blank_threshold:11,blank_max_ms:2,notch:.95,notch_width:8,notch_threshold:14,nr:.14444444444444443,mask_strength:.3,multi_strength:.3,gate_threshold:-34,gate_depth:16,gate_hold:80,gate_release:140,gain:10**(6/20)};
let digitalOutputGain=1;
function fixedSsbOutput(){return !document.body.classList.contains("digital-mode");}
function syncRxVolume(){const el=$('rx-volume');if(!el)return;const db=Math.max(-12,Math.min(12,Math.round(20*Math.log10(Math.max(.001,Number($('gain').value)))-6)));$('gain').value=String(10**((6+db)/20));el.value=String(db);$('rx-volume-out').textContent=(db>0?"+":"")+db+" dB";}
function rxVolumeChanged(value){const db=Math.max(-12,Math.min(12,Number(value)||0));$('gain').value=String(10**((6+db)/20));syncRxVolume();sendLiveSettings();}
const formats={band_low:v=>v+' Hz',band_high:v=>v+' Hz',adjacent_frequency:v=>v+' Hz',adjacent_width:v=>v+' Hz',notch_frequency:v=>(v/1000).toFixed(2)+' kHz',blank_threshold:v=>v==0?'Off':v+'×',blank_max_ms:v=>v+' ms',notch:v=>Math.round(v*100)+'%',notch_width:v=>v+' Hz',notch_threshold:v=>v+' dB',nr:v=>Math.round(v*100)+'%',mask_strength:v=>Math.round(v*100)+'%',multi_strength:v=>Math.round(v*100)+'%',gate_threshold:v=>v+' dBFS',gate_depth:v=>v+' dB',gate_hold:v=>v+' ms',gate_release:v=>v+' ms',gain:v=>v+'×'};
function chainOrder(){return ['spectral'];}
function chainEnabled(){return {spectral:true,mask:false,multi:false};}
function chainStrength(){return {spectral:spectralStrengthForLevel($('cf-spectral-level')?.value),mask:0,multi:0};}
const cfGatePresets={
 off:null,
 gentle:{threshold:-35,depth:6,hold:150,release:230},
 moderate:{threshold:-32,depth:10,hold:150,release:230},
 strong:{threshold:-30,depth:12,hold:90,release:170}
};
const dpdfGatePresets={off:null,gentle:{threshold:-45,depth:6,hold:150,release:450},moderate:{threshold:-45,depth:10,hold:150,release:450},strong:{threshold:-45,depth:12,hold:150,release:450}};
function gatePresets(){return fixedSsbOutput()&&$('live-engine').value==='dpdfnet'?dpdfGatePresets:cfGatePresets;}
let lastGateProfileSet=cfGatePresets;
const gateModeState={ssb:null,digital:{enabled:false,threshold:-34,depth:16,hold:80,release:140}};
function captureGateState(){return {enabled:$('enable_gate').checked,threshold:Number($('gate_threshold').value),depth:Number($('gate_depth').value),hold:Number($('gate_hold').value),release:Number($('gate_release').value)};}
function restoreGateMode(from,to){if(from===to)return;gateModeState[from]=captureGateState();const v=gateModeState[to];if(v){applyGateValues(v);$('enable_gate').checked=v.enabled;}lastGateProfileSet=gatePresets();syncGateProfile();}
function applyGateValues(v){for(const [id,val] of Object.entries({gate_threshold:v.threshold,gate_depth:v.depth,gate_hold:v.hold,gate_release:v.release})){$(id).value=val;$(id+'_out').textContent=formats[id](val);}}
function syncGateEngine(){const sel=$('gate-profile'),profiles=gatePresets();if(profiles!==lastGateProfileSet){const old=sel.value;lastGateProfileSet=profiles;if($('enable_gate').checked&&profiles[old])applyGateValues(profiles[old]);}for(const name of ['gentle','moderate','strong']){const p=profiles[name];sel.querySelector('option[value='+name+']').textContent=name[0].toUpperCase()+name.slice(1)+': '+p.threshold+' dBFS / '+p.depth+' dB';}syncGateProfile();}
function syncGateProfile(){
 const selector=$('gate-profile');if(!selector)return;
 if(!$('enable_gate').checked){selector.value='off';return;}
 let found='custom';
 for(const [name,p] of Object.entries(gatePresets())){
  if(!p)continue;
  if(Number($('gate_threshold').value)===p.threshold&&Number($('gate_depth').value)===p.depth&&Number($('gate_hold').value)===p.hold&&Number($('gate_release').value)===p.release){found=name;break;}
 }
 selector.value=found;
}
function applyGateProfile(name){
 if(name==='custom'){msg('Use the individual gate controls in Configure processing.');return;}
 const v=gatePresets()[name];if(name!=='off'&&!v)return;
 if(v){
  applyGateValues(v);
 }
 $('enable_gate').checked=!!v;chainChanged();
 msg(v?'Time gate: '+name+' — test against weak syllables; not a guaranteed speech-safe setting.':'Time gate OFF — broadband stages unchanged.');
}
function syncChainVisuals(){for(const card of document.querySelectorAll('#chain-list .chain-item'))card.classList.toggle('stage-off',!$('chain_'+card.dataset.chain).checked);
$('chain-summary').textContent='Order: '+chainOrder().map(x=>({spectral:'Spectral',mask:'Mask',multi:'Multi-frame'}[x])).join(' → ')+' · enabled: '+Object.entries(chainEnabled()).filter(([k,v])=>v).map(([k])=>k).join(', ')+' · time gate '+($('enable_gate').checked?'ON':'OFF');}
function chainChanged(){syncGateProfile();syncChainVisuals();syncCfButtons();if(!applyingSuppression)markCustomSuppression();sendLiveSettings();}
function moveChain(name,dir){markCustomSuppression();const box=$('chain-list'),card=box.querySelector('[data-chain="'+name+'"]');if(dir<0&&card.previousElementSibling)box.insertBefore(card,card.previousElementSibling);
else if(dir>0&&card.nextElementSibling)box.insertBefore(card.nextElementSibling,card);chainChanged();}

function updateControl(el){if(el.id==='cf-spectral-level'&&!applyingSuppression){applySuppressionLevel(el.value,true);return;}if(el.id==='gain')syncRxVolume();if(['gate_threshold','gate_depth','gate_hold','gate_release'].includes(el.id))syncGateProfile();if(!applyingSuppression&&['multi_strength','mask_strength','nr'].includes(el.id))markCustomSuppression();const out=$(el.id+'_out');if(out)out.textContent=formats[el.id](Number(el.value));if(typeof sendLiveSettings==='function')sendLiveSettings();if(el.id==='notch_frequency'&&$('notch_manual').checked)$('notch-status').textContent='Manual notch at '+(Number(el.value)/1000).toFixed(2)+' kHz';if(typeof drawSpectrum==='function')drawSpectrum();}
