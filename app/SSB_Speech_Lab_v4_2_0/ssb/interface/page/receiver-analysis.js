function suppressionOn(){return suppressionEnabled;}
function playButtonLabel(){
 const el=$('live-play');if(!el)return;
 const liveAudio=live.sourceMode==='usb';
 el.textContent=liveAudio?(live.muted?'Unmute':'Mute'):(live.muted?'▶ Play':'Ⅱ Pause');
 el.setAttribute('aria-label',liveAudio?(live.muted?'Unmute live audio':'Mute live audio'):(live.playing?'Pause':'Play'));
}
function toggleMute(){
 if(!live.ctx||!live.muteGain)return;
 live.muted=!live.muted;
 live.muteGain.gain.setTargetAtTime(live.muted?0:1,live.ctx.currentTime,0.02);
 playButtonLabel();
}
async function toggleRecord(){
 const b=$('live-record');
 if(live.fileRec||live.sourceMode==='file'){toggleFileRecord();return;}
 if(b.dataset.recording==='1'){
  await recordStop();
  b.dataset.recording='0';b.textContent='● Record';
  return;
 }
 try{
  let dev=$('device').value;if(!/^\d+$/.test(dev)){await devices();dev=$('device').value;}
  if(!/^\d+$/.test(dev))throw Error('No capture device selected. Scan devices and choose the radio input.');
  const r=await api('/api/record/start','POST',{device:Number(dev)});
  b.dataset.recording='1';b.textContent='■ Stop record';
  msg('Recording to '+r.file);
 }catch(e){msg('Record failed: '+e.message,true);}
}
function liveSuppressionChanged(){
 const bypass=!suppressionOn();
 const version=++bypassRevision;
 if(!live.playing||!live.outputNode){sendLiveSettings();return;}
 // Old-model AGC must not amplify the reference when switching A/B.
 // Crossfade through zero before clearing its learned level, and back out.
 fadeLiveOutput(0,45);
 setTimeout(()=>{
  if(version!==bypassRevision||!live.playing)return;
  live.outputNode.port.postMessage({type:'reset_matching'});
  sendLiveSettings();
  fadeLiveOutput(1,85);
 },55);
 liveSay(bypass?'BASELINE: receiver filters only; level restored to reference.':'PROCESSED: enhancement active; RMS matching recalibrating.');
}
// Detect stable peaks in ORIGINAL input with independent 32768-point (~1.46 Hz)
// FFT. The display can retain its faster 16384-point FFT; no audio buffering is added.
// Record the measured notch positions independently of enhancement/A-B state.
// Compact one-second log, plus lock/hold state changes for diagnosing dropouts.
function logSolarDiagnostics(result,notches){
 const now=Date.now();const signature=result.mode+'|'+result.lines+'|'+(result.held||0);
 if(now-live.solarLastLog<950 && live.solarLastSignature===signature)return;
 live.solarLastLog=now;live.solarLastSignature=signature;
 live.solarLog.push({t:new Date(now).toISOString(),mode:result.mode||'unknown',spacing:result.spacing,
  active:result.active??0,held:result.held||0,notches:(notches||[]).map(n=>({freq:+n.freq.toFixed(2),width:+n.width.toFixed(2),depth:+n.depth.toFixed(3)})),
  events:result.events||{}});
 if(live.solarLog.length>6000)live.solarLog.splice(0,1000);
}
function saveSolarDiagnostics(){
 const quote=x=>'"'+String(x??'').replace(/"/g,'""')+'"';
 const rows=['time_utc,mode,spacing_hz,observed,held,frequencies_hz,widths_hz,depths,locks,reacquisitions,expirations'];
 for(const r of live.solarLog)rows.push([r.t,r.mode,r.spacing??'',r.active,r.held,
  r.notches.map(n=>n.freq).join(';'),r.notches.map(n=>n.width).join(';'),r.notches.map(n=>n.depth).join(';'),
  r.events.locks||0,r.events.reacquired||0,r.events.expired||0].map(quote).join(','));
 const url=URL.createObjectURL(new Blob([rows.join('\n')+'\n'],{type:'text/csv'}));
 const a=document.createElement('a');a.href=url;a.download='SSB_solar_diagnostics_'+new Date().toISOString().replace(/[:.]/g,'-')+'.csv';
 document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
}
function snrState(path){live.snrMeters=live.snrMeters||{};return live.snrMeters[path]||(live.snrMeters[path]={});}
function snrId(path){return path==='input'?'input-snr':'snr';}
function renderSnr(value,path){
 const state=snrState(path),id=snrId(path);
 const txt=$(id+'-text'),bar=$(id+'-bar'),track=$(id+'-track');
 if(!txt||!bar||!track)return;
 const clamped=Math.max(-30,Math.min(30,value));
 if(state.snrShown!=null&&Math.abs(clamped-state.snrShown)<0.1)return;
 state.snrShown=clamped;
 const shown=Math.abs(clamped)<0.05?0:clamped;
 txt.textContent=(shown>0?'+':'')+shown.toFixed(1)+' dB';
 bar.style.width=(((clamped+30)/60)*100).toFixed(1)+'%';
 bar.dataset.level=shown<-6?'low':(shown<10?'mid':'high');
 track.setAttribute('aria-valuenow',clamped.toFixed(1));

}
function clearSnrMeter(path){
 if(!path){clearSnrMeter('input');clearSnrMeter('output');return;}
 const state=snrState(path),id=snrId(path);
 state.powers=null;state.snrValue=null;state.snrShown=null;state.snrLastAt=null;
 const txt=$(id+'-text'),bar=$(id+'-bar'),track=$(id+'-track');
 if(txt)txt.textContent='— dB';
 if(bar){bar.style.width='0%';bar.dataset.level='idle';}
 if(track)track.setAttribute('aria-valuenow','-30');

}
// Estimate the noise floor from quiet intervals in the same passband.
function estimateAfSnr(powers){
 if(powers.length<10)return null;
 const sorted=powers.slice().sort((a,b)=>a-b);
 const noise=sorted[Math.floor((sorted.length-1)*.2)];
 const recent=powers.slice(-3).sort((a,b)=>a-b);
 const excess=recent[1]/noise-1;
 return excess>.05?10*Math.log10(excess):null;
}
function updateSnrMeter(db,path,bandKey){
 let state=snrState(path);
 if(state.snrBandKey!==bandKey){
  clearSnrMeter(path);state.snrBandKey=bandKey;
 }
 if(!Number.isFinite(db)||db<-115){clearSnrMeter(path);return null;}
 const powers=state.powers||(state.powers=[]);
 powers.push(10**(db/10));
 if(powers.length>80)powers.shift();
 const estimate=estimateAfSnr(powers);
 if(estimate===null){
  if(state.snrShown!=null){
   const id=snrId(path);
   $(id+'-text').textContent='— dB';
   $(id+'-bar').style.width='0%';$(id+'-bar').dataset.level='idle';
   $(id+'-track').setAttribute('aria-valuenow','-30');
   state.snrShown=null;state.snrValue=null;state.snrLastAt=null;
  }
  return null;
 }
 const now=performance.now();
 const dt=state.snrLastAt==null?.1:Math.max(.02,Math.min(.3,(now-state.snrLastAt)/1000));
 state.snrLastAt=now;
 const alpha=1-Math.exp(-dt/.22);
 state.snrValue=state.snrValue==null?estimate:state.snrValue+(estimate-state.snrValue)*alpha;
 renderSnr(state.snrValue,path);
 return state.snrValue;
}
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
let ifModePreference='auto';
function setIfMode(mode){
 ifModePreference=mode;
 live.ifNode?.port.postMessage({type:'mode',mode});
 updateIfStatus();
}
function toggleIfMode(event){
 if(event.shiftKey){setIfMode('auto');return;}
 setIfMode($('if-mode-btn').dataset.mode==='af'?'if':'af');
}
function updateIfStatus(){
 const button=$('if-mode-btn');
 const mode=ifModePreference==='auto'?live.ifMode:ifModePreference;
 if(mode==='af'||mode==='if'){
  button.dataset.mode=mode;
  button.textContent=mode.toUpperCase();
 }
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
 // IC-7300 IF output is 12.0 kHz; hold it rather than auto-detecting.
 live.ifCarrier=12000;live.ifManual=true;live.ifCarrierLocked=true;
 $('if-carrier').value=12000;
 updateIfCarrierButton();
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
 const v=$('if-sideband').value,btn=$('if-sideband-btn');
 if(btn){btn.textContent=v==='auto'?'SSB':v.toUpperCase();btn.classList.toggle('active',v!=='auto');}
 const st=$('if-sideband-state');if(st)st.textContent=v.toUpperCase();
}
function cycleIfSideband(){
 const sel=$('if-sideband');
 sel.value=IF_SIDEBANDS[(IF_SIDEBANDS.indexOf(sel.value)+1)%IF_SIDEBANDS.length];
 ifSidebandChanged();
}
function effectiveIfSide(){
 const v=$('if-sideband')?.value;
 if(v==='usb'||v==='lsb')return v;
 if(Number.isFinite(live.rigHz))return sidebandForFrequency(live.rigHz,appMode==='digital');
 return 'usb';
}
function applyIfSideband(){
 if(!$('if-sideband')||$('if-sideband').value!=='auto')return;
 const side=effectiveIfSide();
 if(side===live.ifAutoSide)return;
 live.ifAutoSide=side;
 try{live.ifNode?.port.postMessage({type:'sideband',side});}catch(e){}
 if(Number.isFinite(live.rigHz))applyRadioSideband(live.rigHz).catch(()=>{});
}
function ifSidebandChanged(){
 const v=$('if-sideband').value;
 if(v==='usb'||v==='lsb')live.ifPreferredSide=v;
 updateIfSideband();
 const side=effectiveIfSide();
 try{live.ifNode?.port.postMessage({type:'sideband',side});}catch(e){}
 if((v==='usb'||v==='lsb')&&appMode==='ssb')api('/api/rig/mode','POST',{mode:v}).catch(()=>{});
}
function applyCombNotches(){
 if(!window.__ssbLiveReady)return [];
 const solarOn=$('solar_comb').checked,furnaceOn=$('furnace_comb').checked,list=[];
 if($('enable_notch').checked&&!$('notch_manual').checked)list.push(...(live.generalNotches||[]));
 if(solarOn)list.push(...(live.solarNotches||[]).map(n=>({...n,kind:'solar'})));
 if(furnaceOn)list.push(...(live.furnaceNotches||[]).map(n=>({...n,kind:'furnace'})));
 autoNotches=mergeCombNotches(list);setReceiverNotches(autoNotches,solarOn||furnaceOn);return autoNotches;
}

function syncFurnaceTimer(){
 if(!window.__ssbLiveReady)return;
 const on=!!($('furnace_comb')?.checked&&live.playing&&live.ctx?.sampleRate!==48000);
 if(on&&!live.furnaceTimer)live.furnaceTimer=setInterval(runFurnaceScan,8);
 else if(!on&&live.furnaceTimer){clearInterval(live.furnaceTimer);live.furnaceTimer=null;}
}
const FURNACE_MODE_LOW_HZ={ssb:120,digital:200};
function furnaceFloorHz(){
 if($('furnace_filter_low')?.checked)return FURNACE_MODE_LOW_HZ[appMode==='digital'?'digital':'ssb'];
 return 800;
}
function runFurnaceScan(spectrum=null,hz=null){
 if(!live.playing||!live.furnaceAnalyser||!$('furnace_comb').checked)return;
 const ca=live.furnaceAnalyser,hd=spectrum||new Float32Array(ca.frequencyBinCount);
 if(!spectrum)ca.getFloatFrequencyData(hd);
 const result=live.furnaceTracker.update(hd,hz||live.ctx.sampleRate/ca.fftSize,furnaceFloorHz(),processingHighHz());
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
 // Deduplicate within each detector only. Capacity is assigned per stage in
 // ReceiverNotchBank, including separate manual and adjacent controls.
 const out=[];
 for(const n of list.slice().sort((a,b)=>(b.depth||0)-(a.depth||0))){
  if(out.every(x=>x.kind!==n.kind||Math.abs(x.freq-n.freq)>Math.max(6,Math.min(20,Math.min(x.width||8,n.width||8)*.6))))out.push(n);
 }
 return out;
}
function createAfMeterTap(source){
 const hp=live.ctx.createBiquadFilter(),lp=live.ctx.createBiquadFilter(),an=live.ctx.createAnalyser();
 hp.type='highpass';lp.type='lowpass';hp.Q.value=lp.Q.value=.7071;an.fftSize=4096;
 source.connect(hp);hp.connect(lp);lp.connect(an);an.connect(live.silent);
 return {hp,lp,an,data:new Float32Array(an.fftSize)};
}
function afMeterDb(tap,low,high){
 if(!tap)return null;tap.hp.frequency.value=low;tap.lp.frequency.value=high;
 tap.an.getFloatTimeDomainData(tap.data);let power=0;for(const x of tap.data)power+=x*x;
 return 10*Math.log10(power/tap.data.length+1e-20);
}
function showAfMeterPair(){
 const lo=Number($('band_low').value),hi=processingHighHz();
 const input=afMeterDb(live.afInputMeter,lo,hi),output=afMeterDb(live.afOutputMeter,lo,hi);
 for(const [db,id] of [[input,'rms-demod'],[output,'rms-speaker']]){
  $(id).textContent=Number.isFinite(db)?db.toFixed(1)+' dBFS':'— dBFS';
  setLevelBar(id+'-bar',db);
 }
 const bandKey=lo+'|'+hi;
 const inputSnr=updateSnrMeter(input,'input',bandKey);
 if(!suppressionOn()){
  // Bypass feeds the receiver reference to output. Compare the same estimate,
  // independent of the buffering delay in the selected enhancement engine.
  if(snrState('output').snrBandKey!=='bypass'){
   clearSnrMeter('output');snrState('output').snrBandKey='bypass';
  }
  if(inputSnr===null)clearSnrMeter('output');
  else renderSnr(inputSnr,'output');
 }else updateSnrMeter(output,'output',bandKey+'|'+live.activeEngine+'|'+$('enable_gate').checked);
}
function displaySpectrum(an){
 const data=new Float32Array(an.frequencyBinCount);
 an.getFloatFrequencyData(data);
 const binHz=live.ctx.sampleRate/an.fftSize;
 return Array.from({length:SPECTRUM_MAX_HZ/2+1},(_,i)=>{
  const bin=Math.min(data.length-1,i*2/binHz);
  const lo=Math.floor(bin),hi=Math.min(data.length-1,lo+1);
  const a=Number.isFinite(data[lo])?data[lo]:-160;
  const b=Number.isFinite(data[hi])?data[hi]:-160;
  return a+(b-a)*(bin-lo);
 });
}
function liveScan(){
 if(!live.playing||!live.analyser||!live.frontNode){liveProcessedSpectrum=null;clearSnrMeter();return;}
 checkOutputBoost();
 const an=live.analyser;
 // Raw demodulated AF before blanking, bandpass, AFN, solar/furnace or NR.
 // The post-front-end reference remains separate for the existing SNR/level meters.
 liveSpectrum=displaySpectrum(an);
 // The audio waterfall is the demodulated audio band (AF, or IF after the
 // decoder), not the raw capture: 0-3 kHz is what the operator listens to.
 wfSource={points:liveSpectrum,spanHz:SPECTRUM_MAX_HZ,binHz:2};
 if(live.sourceMode==='usb'&&live.ifMode==='if'&&live.ifNode){
 const est=estimateIfCarrier();
 if(est&&$('usb-if-status'))$('usb-if-status').title='IF '+(live.ifCarrier/1000).toFixed(1)+' kHz · '+est.side.toUpperCase();
 }
 if(live.preGainAnalyser){
  liveProcessedSpectrum=displaySpectrum(live.preGainAnalyser);
  // The temporal monitor follows what reaches the speaker; the static graph
  // above still shows the input curve for tuning and diagnostics.
  if(live.bandAnalyser){
   live.bandHP.frequency.value=Number($('band_low').value);
   live.bandLP.frequency.value=Number($('band_high').value);
   const b=new Float32Array(live.bandAnalyser.fftSize);
   live.bandAnalyser.getFloatTimeDomainData(b);
   let s=0;for(let i=0;i<b.length;i++)s+=b[i]*b[i];
   live.passbandSpeakerDb=10*Math.log10(s/b.length+1e-20);
  }
 }
 showAfMeterPair();
 if(!txDisplayActive())$('spectrum-kind').textContent='Live · raw input AF / filtered AF (pre-gain) · '+$('live-engine').selectedOptions[0].text;
 drawSpectrum();
 const solarOn=$('solar_comb').checked,furnaceOn=$('furnace_comb').checked;
 if(solarOn||furnaceOn){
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
 }
}
function runAutoNotchScan(){
 if(!live.playing||!live.notchAnalyser)return;
 if(!$('enable_notch').checked||$('notch_manual').checked){live.tracks=[];live.generalNotches=[];return;}
 const an=live.notchAnalyser,bins=an.frequencyBinCount,fftHz=live.ctx.sampleRate/an.fftSize;
 const d=new Float32Array(bins);an.getFloatFrequencyData(d);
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
    nearest.depth=.75*nearest.depth+.25*c.depth;nearest.count=nearest.missed?1:Math.min(15,nearest.count+1);nearest.stable=(nearest.missed===0&&Math.abs(nearest.freq-c.freq)<=7&&c.width<=18&&c.score>=threshold+8)?(nearest.stable||0)+1:0;nearest.missed=0;nearest.matched=true;}
  else live.tracks.push({...c,count:1,stable:c.width<=18&&c.score>=threshold+8?1:0,missed:0,matched:true});
 }
 for(const tr of live.tracks)if(!tr.matched){tr.missed++;tr.stable=0;}
 live.tracks=live.tracks.filter(t=>t.missed<=4).slice(0,40);
 const ready=live.tracks.filter(x=>(x.count>=8||x.stable>=3)&&x.missed<=2).sort((a,b)=>b.count-a.count).slice(0,8);
 live.generalNotches=ready.map(x=>({freq:x.freq,width:x.width,depth:x.depth,kind:'tone'}));
 applyCombNotches();
 updateSuppressionSummary(ready.length?'Auto tracking '+ready.length+' tone(s)':'No stable tone detected');
 $('notch-status').textContent=ready.length?'Automatic: '+ready.length+' notches, each with tracked frequency / width / depth':'Automatic tracking active · no persistent tone identified';
 drawSpectrum();
}

let appMode='ssb',savedBlanker=false,savedNotch=false,savedSolar=false,digitalCursor=0,digitalPoll=null,digitalFreqManual=false,digitalTextRaw='',digitalModeTouched=false,digitalFeedStarted=false,digitalFeedAgc=0;

refreshProcessingPanels();
setDefaultBand();

loadIfCarrier();
rigTrackReady=true;pollRig();setInterval(pollRig,1500);setInterval(refreshSwrPeak,100);$('rig-band-track').addEventListener('pointerdown',rigDragStart);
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
pollMeter();setInterval(pollMeter,RADIO_METER_POLL_MS);
pollTxSpectrum();setInterval(pollTxSpectrum,150);
$('rig-rf-gain').addEventListener('input',()=>{rxLevelEditing=true;});
for(const event of ['blur','pointercancel'])$('rig-rf-gain').addEventListener(event,()=>{rxLevelEditing=false;});
pollRigRxControls();setInterval(()=>{if(!voiceState.ptt&&!voiceLocalHeld&&!digitalPttOn)pollRigRxControls();},3000);
pollTxControls();setInterval(pollTxControls,5000);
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
 if(fixedSsbOutput()&&!hasRadioBandMemorySettings()){for(const id of ['enable_blanker','enable_notch']){$(id).checked=true;toggleStage($(id));}$('notch_manual').checked=false;manualNotchChanged();applySuppressionLevel(3,true);}
 setDefaultBand();
 tab('usb');
}
autoStartLiveInput();

const CALL_RE=/\b[A-Z]{1,3}[0-9][A-Z]{1,3}[A-Z]?(?:\/[A-Z0-9]{1,3})?\b/g;
