// Browser-only bridge. All policy and acquisition logic is in adaptive_rx.js.
// State is local to the host; the engine selector is never written here.
let adaptiveSession=null, adaptiveProfile=null;
function adaptiveActive(){return !!$('adaptive-rx')?.checked&&appMode==='ssb'&&suppressionOn()&&!remotePage();}
function adaptiveReset(){
 adaptiveSession=null;adaptiveProfile=null;
}
function adaptiveEnsure(){
 const key=[live.sourceId,live.rigHz??'',effectiveIfSide(),$('band_low').value,$('band_high').value].join('|');
 if(!adaptiveSession||adaptiveSession.key!==key){
   adaptiveSession={key,policy:new SSBAdaptiveRx.AdaptivePolicy(),furnace:new SSBAdaptiveRx.FurnaceAcquisition(new FurnaceCombTracker()),solar:new SolarCombTracker('fast60'),lastScan:null,lastSolar:-Infinity,furnaceNotches:[],solarNotches:[],input:{snr:null,diffuse:false}};
   adaptiveProfile=SSBAdaptiveRx.selectProfile($('live-engine').value,'unknown','unknown');
 }
 return adaptiveSession;
}
function adaptiveEffective(){
 if(!adaptiveActive())return null;
 return adaptiveEnsure()&&adaptiveProfile;
}
function adaptiveVadConfig(){
 const p=adaptiveEffective();
 return p?p.vad:{mode:$('vad-mode').value,attack_ms:Number($('vad-attack').value),hold_ms:Number($('vad-hold').value),release_ms:Number($('vad-release').value),threshold:Number($('vad-threshold').value)};
}
function effectiveVadMode(){return adaptiveVadConfig().mode;}
function adaptiveFront(params){
 const p=adaptiveEffective();
 if(!p)return params;
 return {...params,enable_blanker:p.impulse,enable_notch:p.furnace||p.solar,notch:p.notch,notch_manual:false,adjacent_enable:false,blanker_mode:'classic',blank_threshold:11,blank_max_ms:2};
}
function adaptiveCF(params){
 const p=adaptiveEffective();
 if(!p)return params;
 const enabled=Object.fromEntries(Object.entries(p.cf).map(([k,v])=>[k,v>0]));
 return {...params,enable_nr:Object.values(enabled).some(Boolean),chain_order:['mask','spectral','multi'],chain_enabled:enabled,chain_strength:{...p.cf},adaptive_wide_noise:false,enable_gate:false};
}
function adaptiveNotches(){
 const p=adaptiveEffective(),s=adaptiveSession;
 if(!p||!s)return [];
 return mergeCombNotches([...(p.solar?s.solarNotches:[]),...(p.furnace?s.furnaceNotches:[])]);
}
function adaptiveStatus(){
 const p=adaptiveProfile,s=adaptiveSession,el=$('adaptive-rx-status');
 if(!el)return;
 if(!adaptiveActive()||!p||!s){el.textContent='Automatic profiles inactive';return;}
 const snr=s.input.snr==null?'uncertain':s.input.snr.toFixed(1)+' dB (estimate)';
 const cf=Object.entries(p.cf).map(([k,v])=>k+' '+Math.round(v*100)+'%').join(' / ');
 el.textContent=p.noise+' · input S/N '+snr+' · '+(p.engine==='conventional'?cf:'DPDF '+Math.round(p.wet*100)+'% wet')+' · blanker '+(p.impulse?'on':'off')+' · solar '+(p.solar?'on':'off')+' · furnace '+(p.furnace?'on':'off')+' · '+(listeningMode==='contest'?'VAD baseline (contest)':'CNN-GRU guarded');
}
function adaptiveRefresh(now){
 const s=adaptiveEnsure(),next=s.policy.update($('live-engine').value,s.input,now);
 const changed=JSON.stringify(next)!==JSON.stringify(adaptiveProfile);
 adaptiveProfile=next;
 if(changed)sendLiveSettings();
}
function adaptiveTrackerScan(){
 if(!adaptiveActive()||!live.playing||!live.furnaceAnalyser)return;
 const s=adaptiveEnsure(),now=performance.now();
 if(s.lastScan!=null&&now-s.lastScan>160){s.furnace.reset();s.solar.reset();s.furnaceNotches=[];s.solarNotches=[];s.policy.furnace=false;s.policy.solar=false;s.lastSolar=-Infinity;}
 s.lastScan=now;
 const a=live.furnaceAnalyser,d=new Float32Array(a.frequencyBinCount);
 a.getFloatFrequencyData(d);
 const f=s.furnace.update(d,live.ctx.sampleRate/a.fftSize,800,processingHighHz());
 s.policy.furnace=f.active;s.furnaceNotches=f.notches.map(n=>({...n,kind:'furnace'}));
 if(live.adaptiveSolarAnalyser&&now-s.lastSolar>=48){
   s.lastSolar=now;
   const a=live.adaptiveSolarAnalyser,d=new Float32Array(a.frequencyBinCount);a.getFloatFrequencyData(d);
   const r=s.solar.update(d,live.ctx.sampleRate/a.fftSize,Number($('band_low').value),processingHighHz(),14);
   s.policy.solar=(r.mode==='locked'||r.mode==='hold')&&Math.abs((r.spacing||0)-60)<=2&&r.notches.length>0;
   s.solarNotches=s.policy.solar?r.notches.map(n=>({...n,kind:'solar'})):[];
 }
 adaptiveRefresh(now);
 autoNotches=adaptiveNotches();setReceiverNotches(autoNotches,true);
}
function adaptiveObserve(db,hz){
 const s=adaptiveEnsure(),now=performance.now();
 s.input=s.policy.input.observe(db,hz,Math.max(120,Number($('band_low').value)),processingHighHz(),now);
 const x=new Float32Array(live.analyser.fftSize);live.analyser.getFloatTimeDomainData(x);
 s.policy.observeImpulse(SSBAdaptiveRx.impulseEvidence(x),now);
 adaptiveRefresh(now);adaptiveStatus();syncFurnaceTimer();
}
function adaptiveToggle(force){
 const el=$('adaptive-rx');if(!el)return;
 if(typeof force==='boolean')el.checked=force;
 if(remoteCommand({type:'adaptive_rx',enabled:el.checked}))return;
 adaptiveReset();autoNotches=[];live.furnaceNotches=[];live.solarNotches=[];live.furnaceTracker.reset();live.solarTracker.reset();
 stopVad();live.vadError=false;
 syncFurnaceTimer();sendLiveSettings();adaptiveStatus();drawSpectrum();
}
