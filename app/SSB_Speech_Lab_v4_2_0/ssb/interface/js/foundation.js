
var usbDevicesAt=0;
/* Network monitor/bridge state: declared before any control initialisation runs,
   because preset()/drawSpectrum() execute during script evaluation. */
let lanAudio=false,shareNode=null,shareBusy=false,remoteCtx=null,remoteGain=null,remoteAbort=null,remoteOn=false,remoteMuted=false,remoteNext=0;
let hostCmdSeq=0,hostBridgeTimer=null,remoteStateTimer=null,remoteLastState=null,bandDragging=false,hostPlaying=false,applyingRemoteParams=false;
let hostClaimPending=false,hostLoop=false;
const HOST_ID=Math.random().toString(36).slice(2)+Date.now().toString(36);
const UI_BUILD=Number(document.documentElement.dataset.uiBuild);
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
let suppressionLevel=4;
let lastPresetLevel=4;
let applyingSuppression=false;
// Strengths are order-independent and indexed [multi,mask,spectral] by the ladder.
// Level 4 (0.10/0.25/0.50) and the mask>spectral>multi order were re-measured on
// speaker-disjoint development and confirmation sets (experiments/cf3-tuning-20261108):
// no SNR-specific strength table or noise floor beat this setting, so none is offered.
const suppressionLadder=[[0.02,0.18,0.28],[0.04,0.2,0.34],[0.06,0.22,0.39],[0.1,0.25,0.5],[0.1,0.3,0.54],[0.1,0.34,0.58],[0.1,0.42,0.67],[0.13,0.51,0.77],[0.16,0.6,0.87],[0.28,0.6,0.95]];
const defs={band_low:80,band_high:3000,adjacent_frequency:3100,adjacent_width:300,notch_frequency:1200,blank_threshold:11,blank_max_ms:2,notch:.95,notch_width:8,notch_threshold:14,nr:.3,mask_strength:.3,multi_strength:.3,gate_threshold:-34,gate_depth:16,gate_hold:80,gate_release:140,gain:1};
const formats={band_low:v=>v+' Hz',band_high:v=>v+' Hz',adjacent_frequency:v=>v+' Hz',adjacent_width:v=>v+' Hz',notch_frequency:v=>(v/1000).toFixed(2)+' kHz',blank_threshold:v=>v==0?'Off':v+'×',blank_max_ms:v=>v+' ms',notch:v=>Math.round(v*100)+'%',notch_width:v=>v+' Hz',notch_threshold:v=>v+' dB',nr:v=>Math.round(v*100)+'%',mask_strength:v=>Math.round(v*100)+'%',multi_strength:v=>Math.round(v*100)+'%',gate_threshold:v=>v+' dBFS',gate_depth:v=>v+' dB',gate_hold:v=>v+' ms',gate_release:v=>v+' ms',gain:v=>v+'×'};
function chainOrder(){return Array.from(document.querySelectorAll('#chain-list .chain-item')).map(x=>x.dataset.chain);}
function chainEnabled(){return Object.fromEntries(['spectral','mask','multi'].map(x=>[x,$('chain_'+x).checked]));}
function chainStrength(){return {spectral:Number($('nr').value),mask:Number($('mask_strength').value),multi:Number($('multi_strength').value)};}
const gatePresets={
 off:null,
 gentle:{threshold:-35,depth:6,hold:150,release:230},
 moderate:{threshold:-32,depth:10,hold:150,release:230},
 strong:{threshold:-30,depth:12,hold:90,release:170}
};
function syncGateProfile(){
 const selector=$('gate-profile');if(!selector)return;
 if(!$('enable_gate').checked){selector.value='off';return;}
 let found='custom';
 for(const [name,p] of Object.entries(gatePresets)){
  if(!p)continue;
  if(Number($('gate_threshold').value)===p.threshold&&Number($('gate_depth').value)===p.depth&&Number($('gate_hold').value)===p.hold&&Number($('gate_release').value)===p.release){found=name;break;}
 }
 selector.value=found;
}
function applyGateProfile(name){
 if(name==='custom'){msg('Use the individual gate controls in Configure processing.');return;}
 const v=gatePresets[name];if(name!=='off'&&!v)return;
 if(v){
  const set={gate_threshold:v.threshold,gate_depth:v.depth,gate_hold:v.hold,gate_release:v.release};
  for(const [id,val] of Object.entries(set)){$(id).value=val;updateControl($(id));}
 }
 $('enable_gate').checked=!!v;chainChanged();
 msg(v?'Time gate: '+name+' — test against weak syllables; not a guaranteed speech-safe setting.':'Time gate OFF — broadband stages unchanged.');
}
function syncChainVisuals(){for(const card of document.querySelectorAll('#chain-list .chain-item'))card.classList.toggle('stage-off',!$('chain_'+card.dataset.chain).checked);
$('chain-summary').textContent='Order: '+chainOrder().map(x=>({spectral:'Spectral',mask:'Mask',multi:'Multi-frame'}[x])).join(' → ')+' · enabled: '+Object.entries(chainEnabled()).filter(([k,v])=>v).map(([k])=>k).join(', ')+' · time gate '+($('enable_gate').checked?'ON':'OFF');}
function chainChanged(){syncGateProfile();syncChainVisuals();sendLiveSettings();}
function moveChain(name,dir){markCustomSuppression();const box=$('chain-list'),card=box.querySelector('[data-chain="'+name+'"]');if(dir<0&&card.previousElementSibling)box.insertBefore(card,card.previousElementSibling);
else if(dir>0&&card.nextElementSibling)box.insertBefore(card.nextElementSibling,card);chainChanged();}

function updateControl(el){if(['gate_threshold','gate_depth','gate_hold','gate_release'].includes(el.id))syncGateProfile();if(!applyingSuppression&&['multi_strength','mask_strength','nr'].includes(el.id))markCustomSuppression();$(el.id+'_out').textContent=formats[el.id](Number(el.value));if(typeof sendLiveSettings==='function')sendLiveSettings();if(el.id==='notch_frequency'&&$('notch_manual').checked)$('notch-status').textContent='Manual notch at '+(Number(el.value)/1000).toFixed(2)+' kHz';if(typeof drawSpectrum==='function')drawSpectrum();}
// An averaged spectrum is delivered by the local Python server after loading.
const SPECTRUM_MAX_HZ=3500;
let spectrumData=null,liveSpectrum=null,liveProcessedSpectrum=null,autoNotches=[];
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
