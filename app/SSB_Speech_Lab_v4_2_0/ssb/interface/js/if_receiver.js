function estimateIfCarrier(){
 const an=live.ifAnalyser;if(!an||!live.ctx)return null;
 const buf=live.ifCarrierBuf||(live.ifCarrierBuf=new Float32Array(an.frequencyBinCount));
 an.getFloatFrequencyData(buf);
 const fftHz=live.ctx.sampleRate/an.fftSize;
 const lo=Math.max(1,Math.round(8500/fftHz)),hi=Math.min(buf.length-1,Math.round(15500/fftHz));
 let max=0;
 for(let k=lo;k<=hi;k++){const p=Math.pow(10,buf[k]/10);buf[k]=p;if(p>max)max=p;}
 if(!(max>1e-12))return null;
 // The occupied IF edge is the carrier: USB uses the lower edge and LSB the
 // upper edge. Do not add a 300 Hz audio guard; on a 300 Hz-wide IF that would
 // move the carrier by a whole passband and shift all speech frequencies.
 const thr=max*Math.pow(10,-20/10);
 let loBin=-1,hiBin=-1;
 for(let k=lo;k<=hi;k++){if(buf[k]>=thr){if(loBin<0)loBin=k;hiBin=k;}}
 if(loBin<0)return null;
 const span=(hiBin-loBin)*fftHz;
 const snap=f=>Math.round(f/100)*100;
 // Which side of the IF centre carries the signal? This is the real sideband,
 // independent of the operator's preferred listening side.
 const centre=live.ifCarrier>=8000&&live.ifCarrier<=15500?live.ifCarrier:12000;
 const cbin=Math.max(lo,Math.min(hi,Math.round(centre/fftHz)));
 let above=0,below=0;
 for(let k=lo;k<=hi;k++){if(k>cbin)above+=buf[k];else if(k<cbin)below+=buf[k];}
 const detected=above>below?'usb':'lsb';
 let fc,side;
 if(span>4200){fc=((loBin+hiBin)/2)*fftHz;side='dsb';}
 else if(span>=100){
  const mode=$('if-sideband')?.value||'auto';
  side=mode==='lsb'||mode==='usb'?mode:detected;
  fc=side==='lsb'?hiBin*fftHz:loBin*fftHz;
 } else return null;
 if(Math.abs(fc-snap(fc))<=60)fc=snap(fc);
 return fc>=8000&&fc<=15500?{hz:fc,side}:null;
}
function setIfMode(mode,post=true){
 const m=mode==='af'?'af':'if';
 live.ifMode=m;
 const btn=$('if-mode-btn');
 if(btn){btn.dataset.mode=m;btn.textContent=m==='if'?'IF':'AF';}
 if(post)try{live.ifNode?.port.postMessage({type:'mode',mode:m});}catch(e){}
 updateIfStatus();
}
function toggleIfMode(){
 const btn=$('if-mode-btn');
 setIfMode(btn?.dataset.mode==='af'?'if':'af');
}
function updateIfStatus(){
 const m=live.ifMode;
 const btn=$('if-mode-btn');
 if(btn&&(m==='if'||m==='af')){btn.dataset.mode=m;btn.textContent=m==='if'?'IF':'AF';}
}
function toggleIfCarrier(){
 const box=$('if-carrier-box');
 box.classList.toggle('gone');
 if(!box.classList.contains('gone'))$('if-carrier').focus();
}
function updateIfCarrierButton(){
 const btn=$('if-carrier-toggle');
 if(btn)btn.textContent='Set IF';
}
async function loadIfCarrier(){
 // Default to the IC-7300's 12 kHz real IF, but honour the stored IF centre.
 let hz=12000;
 try{
  const settings=await api('/api/if/carrier');
  if(Number.isFinite(Number(settings.hz))&&Number(settings.hz)>=8000&&Number(settings.hz)<=15500)hz=Number(settings.hz);
 }catch(e){}
 live.ifCarrier=hz;live.ifManual=true;live.ifCarrierLocked=true;
 $('if-carrier').value=Math.round(hz);
 updateIfCarrierButton();
 try{live.ifNode?.port.postMessage({type:'carrier',hz});}catch(e){}
}
async function setIfCarrier(){
 const box=$('if-carrier-box');
 try{
  const hz=Number($('if-carrier').value);
  if(!Number.isFinite(hz)||hz<8000||hz>15500)throw Error('Enter 8000-15500 Hz');
  const r=await api('/api/if/carrier','POST',{hz,manual:true});
  live.ifCarrier=Number(r.hz);live.ifManual=true;live.ifCarrierLocked=true;
  $('if-carrier').value=Math.round(r.hz);
  updateIfCarrierButton();updateIfStatus();
  try{if(live.ifNode&&live.ctx&&live.ctx.state!=='closed')live.ifNode.port.postMessage({type:'carrier',hz:live.ifCarrier});}catch(e){}
  box.classList.add('gone');
 }catch(e){
  box.classList.remove('gone');
  let err=box.querySelector('.if-error');
  if(!err){err=document.createElement('span');err.className='if-error';err.style.color='#ff9c9c';box.appendChild(err);}
  err.textContent=' '+e.message;
 }
}
const IF_SIDEBANDS=['auto','usb','lsb'];
function updateIfSideband(){
 const forced=appMode==='digital';
 const v=forced?'usb':$('if-sideband').value,btn=$('if-sideband-btn');
 if(btn){
  btn.textContent=forced?'USB · Digital':v==='auto'?'SSB':v.toUpperCase();
  btn.classList.toggle('active',forced||v!=='auto');
  btn.disabled=forced; // SSB LSB override must never apply to Digital.
 }
 const st=$('if-sideband-state');if(st)st.textContent=v.toUpperCase();
}
function cycleIfSideband(){
 const sel=$('if-sideband');
 sel.value=IF_SIDEBANDS[(IF_SIDEBANDS.indexOf(sel.value)+1)%IF_SIDEBANDS.length];
 ifSidebandChanged();
}
function effectiveIfSide(){
 // In digital mode always decode the upper IF sideband; SSB can override.
 if(appMode==='digital')return 'usb';
 const v=$('if-sideband')?.value;
 if(v==='usb'||v==='lsb')return v;
 if(Number.isFinite(live.rigHz))return sidebandForFrequency(live.rigHz,false);
 return live.ifAutoSide==='lsb'?'lsb':'usb';
}
function applyIfSideband(){
 const side=effectiveIfSide();
 if(side===live.ifAutoSide)return;
 live.ifAutoSide=side;
 try{live.ifNode?.port.postMessage({type:'sideband',side});}catch(e){}
 // Mode selection is an operator action; do not send CAT mode every poll.
}
function ifSidebandChanged(){
 if(appMode==='digital'){
  updateIfSideband();
  applyIfSideband(); // force USB in the demodulator too
  return;
 }
 const v=$('if-sideband').value;
 if(v==='usb'||v==='lsb')live.ifPreferredSide=v;
 updateIfSideband();
 applyIfSideband();
 if(appMode==='ssb'&&Number.isFinite(live.rigHz))applyRadioSideband(live.rigHz);
}

/* Fallback sideband selection when CAT cannot supply a VFO frequency.
 * Determine signal occupancy relative to the *configured* IF centre.
 * This only chooses LSB vs USB; the decoder still filters exactly 3 kHz.
 */
function measureIfSideband(){
 const an=live.ifAnalyser;
 if(!an||!live.ctx||live.ifMode!=='if')return null;
 const len=an.frequencyBinCount;
 let fft=live.ifLevelBuf;
 if(!fft||fft.length!==len)fft=live.ifLevelBuf=new Float32Array(len);
 an.getFloatFrequencyData(fft);
 const hz=live.ctx.sampleRate/an.fftSize;
 const centre=Number.isFinite(live.ifCarrier)?live.ifCarrier:12000;
 const read=(lo,hi)=>{
  let sum=0,count=0,peak=-160;
  const start=Math.max(1,Math.ceil(lo/hz)),stop=Math.min(len-1,Math.floor(hi/hz));
  for(let k=start;k<=stop;k++){
   const db=fft[k];
   if(!Number.isFinite(db))continue;
   peak=Math.max(peak,db);
   sum+=Math.pow(10,Math.max(-160,db)/10);
   count++;
  }
  return {db:10*Math.log10(Math.max(1e-16,sum/Math.max(1,count))),peak};
 };
 // Exclude 200 Hz nearest the IF centre: carrier bleed may be present.
 return {centre,below:read(centre-3000,centre-200),
               above:read(centre+200,centre+3000)};
}
function updateIfSidebandFromSpectrum(measurement){
 if(!measurement)return;
 const {centre,below,above}=measurement;
 const requested=$('if-sideband')?.value||'auto';
 // NEVER infer lower sideband in Digital, even when CI-V is offline.
 if(appMode==='ssb'&&requested==='auto'&&!Number.isFinite(live.rigHz)&&live.ifNode){
  // Inference requires a meaningful spectral difference in two consecutive
  // observations. Do not switch on noise-only fluctuations.
  const maxPeak=Math.max(below.peak,above.peak);
  const diff=below.db-above.db;
  const candidate=maxPeak>-100&&Math.abs(diff)>=8?(diff>0?'lsb':'usb'):null;
  if(candidate && candidate===live.ifSideCandidate)live.ifSideVotes=(live.ifSideVotes||0)+1;
  else{live.ifSideCandidate=candidate;live.ifSideVotes=candidate?1:0;}
  if(candidate&&live.ifSideVotes>=2&&candidate!==live.ifAutoSide){
   live.ifAutoSide=candidate;
   live.ifNode.port.postMessage({type:'sideband',side:candidate});
  }
 }
 const node=$('usb-if-status');
 if(node){
  const selected=effectiveIfSide().toUpperCase();
  node.textContent='IF '+(centre/1000).toFixed(1)+' kHz · '+selected+
   ' · below '+below.db.toFixed(0)+' dB · above '+above.db.toFixed(0)+' dB';
  node.title='Raw IF spectrum (relative levels): '+(centre-3000)+'–'+centre+
   ' Hz below / '+centre+'–'+(centre+3000)+' Hz above';
 }
}
