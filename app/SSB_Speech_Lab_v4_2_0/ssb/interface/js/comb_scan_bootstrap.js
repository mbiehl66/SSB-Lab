function applyCombNotches(){
 if(!window.__ssbLiveReady)return [];
 if($('notch_manual').checked)return [];
 const solarOn=$('solar_comb').checked,furnaceOn=$('furnace_comb').checked;
 if(!solarOn&&!furnaceOn)return [];
 const list=[];
 if(solarOn)list.push(...(live.solarNotches||[]));
 if(furnaceOn)list.push(...(live.furnaceNotches||[]));
 autoNotches=mergeCombNotches(list);
 setReceiverNotches(autoNotches,true);
 return autoNotches;
}
function syncFurnaceTimer(){
 if(!window.__ssbLiveReady)return;
 const on=!!($('furnace_comb')?.checked&&live.playing&&!$('notch_manual').checked);
 if(on&&!live.furnaceTimer)live.furnaceTimer=setInterval(runFurnaceScan,8);
 else if(!on&&live.furnaceTimer){clearInterval(live.furnaceTimer);live.furnaceTimer=null;}
}
const FURNACE_MODE_LOW_HZ={ssb:120,digital:200};
function furnaceFloorHz(){
 if($('furnace_filter_low')?.checked)return FURNACE_MODE_LOW_HZ[appMode==='digital'?'digital':'ssb'];
 return 800;
}
function runFurnaceScan(){
 if(!live.playing||!live.furnaceAnalyser||!$('furnace_comb').checked||$('notch_manual').checked)return;
 const ca=live.furnaceAnalyser,hd=new Float32Array(ca.frequencyBinCount);ca.getFloatFrequencyData(hd);
 const result=live.furnaceTracker.update(hd,live.ctx.sampleRate/ca.fftSize,furnaceFloorHz(),processingHighHz());
 live.furnaceNotches=result.notches;live.furnaceStatus=result.status;
 applyCombNotches();
 if((++live.furnaceUiTick%12)===0){
  $('furnace-comb-status').textContent=result.status;
  $('notch-status').textContent=[$('solar_comb').checked?live.solarStatus:null,result.status].filter(Boolean).join(' · ');
  updateSuppressionSummary($('solar_comb').checked?live.solarStatus:'Solar off',result.status);
  drawSpectrum();
 }
}
function mergeCombNotches(list){
 const out=[];
 for(const n of list.slice().sort((a,b)=>(b.depth||0)-(a.depth||0))){
  if(out.every(x=>Math.abs(x.freq-n.freq)>Math.max(6,Math.min(20,Math.min(x.width||8,n.width||8)*0.6))))out.push(n);
  if(out.length>=48)break;
 }
 return out;
}
function liveScan(){
 if(!live.playing||!live.analyser||!live.frontNode){liveProcessedSpectrum=null;updateSnrMeter(null);return;}
 if(live.sourceMode==='usb'&&live.ifNode&&((live.ifModeTick=(live.ifModeTick||0)+1)%10===0)){
  const forced=$('if-mode-btn')?.dataset.mode==='af'?'af':'if';
  try{live.ifNode.port.postMessage({type:'mode',mode:forced});}catch(e){}
 }
 checkOutputBoost();
 const an=live.analyser,N=an.fftSize,bins=an.frequencyBinCount,fftHz=live.ctx.sampleRate/N;
 const d=new Float32Array(bins);an.getFloatFrequencyData(d);
 liveSpectrum=Array.from({length:SPECTRUM_MAX_HZ/10+1},(_,i)=>d[Math.min(bins-1,Math.round((i*10)/fftHz))]);
 // The audio waterfall is the demodulated audio band (AF, or IF after the
 // decoder), not the raw capture: 0-3 kHz is what the operator listens to.
 wfSource={points:liveSpectrum,spanHz:3000,binHz:10};
 if(live.sourceMode==='usb'&&live.ifMode==='if'&&live.ifNode&&live.ifModeTick%10===0){
  updateIfSidebandFromSpectrum(measureIfSideband());
 }
 let out=null;
 if(live.procAnalyser){
  // Both taps use the same absolute dBFS scale, before output gain.
  // In Digital bypass mode the actual processed audio is the front-end
  // bandpass/blanker/notch stream, not the inactive suppression branch.
  const outputTap=live.digitalMonitorActive&&!live.digitalMonitorSuppressed
    ?live.dryAnalyser:live.procAnalyser;
  out=new Float32Array(outputTap.frequencyBinCount);
  outputTap.getFloatFrequencyData(out);
  const outputBinHz=live.ctx.sampleRate/outputTap.fftSize;
  liveProcessedSpectrum=Array.from({length:SPECTRUM_MAX_HZ/10+1},(_,i)=>out[Math.min(out.length-1,Math.round((i*10)/outputBinHz))]);
  // Neither curve includes output RMS matching, final amplification or limiter.
  // No per-curve normalization is applied.
  wfSource={points:(wfFiltered&&liveProcessedSpectrum)?liveProcessedSpectrum:liveSpectrum,spanHz:3000,binHz:10};
  if(live.bandAnalyser){
   live.bandHP.frequency.value=Number($('band_low').value);
   live.bandLP.frequency.value=Number($('band_high').value);
   const b=new Float32Array(live.bandAnalyser.fftSize);
   live.bandAnalyser.getFloatTimeDomainData(b);
   let s=0;for(let i=0;i<b.length;i++)s+=b[i]*b[i];
   live.passbandSpeakerDb=10*Math.log10(s/b.length+1e-20);
  }
 }
 // Estimate S/N from the selected pre-amplification spectrum.
 updateSnrMeter(out&&out.length===bins?out:d,bins,fftHz);
 $('spectrum-kind').textContent='Live · input vs processed before output gain (same dBFS scale) · '+$('live-engine').selectedOptions[0].text;
 const solarOn=$('solar_comb').checked,furnaceOn=$('furnace_comb').checked;
 if((solarOn||furnaceOn)&&!$('notch_manual').checked){
  if(solarOn){
   const ca=live.combAnalyser||an;const hd=new Float32Array(ca.frequencyBinCount);ca.getFloatFrequencyData(hd);
   const result=live.solarTracker.update(hd,live.ctx.sampleRate/ca.fftSize,Number($('band_low').value),processingHighHz(),Number($('notch_threshold').value));
   live.solarNotches=result.notches;live.solarStatus=result.status;
   $('solar-comb-status').textContent=result.status;
   $('solar-summary').textContent=`${result.mode}: ${result.lines} verified tones, ${result.held||0} held · acquired ${result.events?.locks||0} / reacquired ${result.events?.reacquired||0} / expired ${result.events?.expired||0}`;
   logSolarDiagnostics(result,result.notches);
  }else{live.solarNotches=[];live.solarStatus='Solar off';}
  if(!furnaceOn){live.furnaceNotches=[];live.furnaceStatus='Furnace comb off';}
  applyCombNotches();
  updateSuppressionSummary(live.solarStatus,live.furnaceStatus);
  $('notch-status').textContent=[solarOn?live.solarStatus:null,furnaceOn?live.furnaceStatus:null].filter(Boolean).join(' · ');
  drawSpectrum();
  return;
 }
 if($('notch_manual').checked){
  autoNotches=[];drawSpectrum();
  updateSuppressionSummary('Manual notch '+(Number($('notch_frequency').value)/1000).toFixed(2)+' kHz');return;
 }
 const threshold=Number($('notch_threshold').value);
 const low=Math.max(120,Number($('band_low').value)),high=processingHighHz();
 let candidates=[];
 for(let k=Math.max(3,Math.ceil(low/fftHz));k<Math.min(bins-3,Math.floor(high/fftHz));k++){
  const v=d[k];if(!Number.isFinite(v)||v<-110||v<d[k-1]||v<d[k+1])continue;
  const ref=[];const radius=Math.max(14,Math.round(75/fftHz));
  for(let j=-radius;j<=radius;j+=3){const b=k+j;
   if(Math.abs(j)>4&&b>=0&&b<bins&&Number.isFinite(d[b]))ref.push(d[b]);}
  if(!ref.length)continue;ref.sort((a,b)=>a-b);
  const floor=ref[Math.floor(ref.length/2)],prominence=v-floor;
  if(prominence<threshold)continue;
  const deltaDen=d[k-1]-2*v+d[k+1];
  const frac=Math.abs(deltaDen)>1e-6?Math.max(-.5,Math.min(.5,.5*(d[k-1]-d[k+1])/deltaDen)):0;
  const half=floor+prominence*.5;
  let a=k,b=k;
  while(a>k-18&&a>1&&d[a-1]>half)a--;
  while(b<k+18&&b<bins-2&&d[b+1]>half)b++;
  const width=Math.min(55,Math.max(3,(b-a+1)*fftHz));
  const depth=Math.max(.2,Math.min(1,(prominence-threshold+4)/15));
  candidates.push({freq:(k+frac)*fftHz,score:prominence,width,depth});
 }
 candidates.sort((a,b)=>b.score-a.score);
 const chosen=[];
 for(const c of candidates){if(chosen.every(x=>Math.abs(x.freq-c.freq)>Math.max(14,c.width)))chosen.push(c);if(chosen.length>=20)break;}
 for(const tr of live.tracks)tr.matched=false;
 for(const c of chosen){let nearest=null,best=Math.max(20,c.width);
  for(const tr of live.tracks){const delta=Math.abs(c.freq-tr.freq);
   if(!tr.matched&&delta<best){nearest=tr;best=delta;}}
  if(nearest){nearest.freq=.7*nearest.freq+.3*c.freq;nearest.width=.7*nearest.width+.3*c.width;
    nearest.depth=.75*nearest.depth+.25*c.depth;nearest.count=Math.min(15,nearest.count+1);nearest.missed=0;nearest.matched=true;}
  else live.tracks.push({...c,count:1,missed:0,matched:true});
 }
 for(const tr of live.tracks)if(!tr.matched)tr.missed++;
 live.tracks=live.tracks.filter(t=>t.missed<=4).slice(0,40);
 const ready=live.tracks.filter(x=>x.count>=5&&x.missed<=2).sort((a,b)=>b.count-a.count).slice(0,8);
 autoNotches=ready.map(x=>({freq:x.freq,width:x.width,depth:x.depth}));
 setReceiverNotches(autoNotches,false);
 updateSuppressionSummary(ready.length?'Auto tracking '+ready.length+' tone(s)':'No stable tone detected');
 $('notch-status').textContent=ready.length?'Automatic: '+ready.length+' notches, each with tracked frequency / width / depth':'Automatic tracking active · no persistent tone identified';
 drawSpectrum();
}

let appMode='ssb',savedBlanker=false,savedNotch=false,savedSolar=false,digitalCursor=0,digitalPoll=null,digitalFreqManual=false,digitalTextRaw='',digitalModeTouched=false,digitalFeedStarted=false,digitalFeedAgc=0;

refreshProcessingPanels();
setDefaultBand();

loadIfCarrier();
pollRig();setInterval(pollRig,1500);$('rig-band-track').addEventListener('pointerdown',rigDragStart);
$('panadapter').addEventListener('pointerdown',scopeDragStart);
$('panadapter').addEventListener('pointermove',e=>{if(scopeDragId!=null&&e.pointerId===scopeDragId)scopeDragMove(e);});
$('panadapter').addEventListener('pointerup',scopeDragEnd);
$('panadapter').addEventListener('pointercancel',scopeDragCancel);
buildBandButtons();
syncWaterfallView();
fitDisplayCanvases();
syncSolarCombWithNotch();
loadRadioOwner();
syncWaterfallSource();
pollMeter();setInterval(pollMeter,3000);
// A page load also brings the radio port up, matching the app's own startup.
api('/api/rig/ensure','POST',{}).catch(()=>{});
// Leave the radio's scope in centre mode (and give it a usable span) so the
// sweep follows the VFO. An earlier build could leave it in fixed mode, and
// the request is idempotent, so any page load may issue it.
api('/api/scope/window','POST',{auto:true}).catch(()=>{});
pollScope();setInterval(pollScope,250);
updateIfSideband();

/* A page whose last source was the live radio input restarts it on load, with
   the chain left in place, instead of waiting for a click. The first ever load
   still starts on the Audio file pane so no microphone is requested unasked. */
function autoStartLiveInput(){
 if(remotePage())return;
 let last='',dev='';
 try{last=localStorage.getItem('ssbLastSource')||'';dev=localStorage.getItem('ssbLastInputDevice')||'';}catch(e){}
 // A remembered input device from before this flag existed also counts as
 // prior live use; an explicit Audio file choice does not.
 if(last!=='usb'&&!(last===''&&dev))return;
 try{
  const saved=localStorage.getItem(SESSION_STATE_KEY)||localStorage.getItem('ssb_user_preset_v39');
  if(saved)applyPreset(JSON.parse(saved),true);
 }catch(e){}
 // Start the conventional chain at the measured 4/10 default. A saved session
 // may contain custom strengths; those still load, but the startup state is
 // predictable and the readout cannot say "Custom" before the user touches it.
 applySuppressionLevel(4,true);
 setDefaultBand();
 tab('usb');
}
autoStartLiveInput();

const CALL_RE=/\b[A-Z]{1,3}[0-9][A-Z]{1,3}[A-Z]?(?:\/[A-Z0-9]{1,3})?\b/g;
