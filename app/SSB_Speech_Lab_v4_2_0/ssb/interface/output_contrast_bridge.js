// Separate, pre-mute speaker-feed measurement, including final output gain and limiter.
// Never used for adaptive control. The filter key is a configuration, NOT the
// continuously moving notch frequencies.
let outputContrastSession=null;
function outputContrastKey(){
 const a=adaptiveEffective(),p=frontEndParams(),c=adaptiveCF(liveParams());
 return JSON.stringify([
 live.sourceId,live.sourceMode,live.ifMode,live.rigHz??null,effectiveIfSide(),appMode,listeningMode,
 suppressionOn(),$('live-engine').value,live.activeEngine,
 p.enable_bandpass,p.band_low,p.band_high,p.band_order,p.enable_blanker,p.blanker_mode,p.blank_threshold,p.blank_max_ms,
 p.enable_notch,p.notch,p.notch_manual,p.notch_frequency,p.notch_width,p.notch_threshold,
 a?a.solar:$('solar_comb').checked,a?a.furnace:$('furnace_comb').checked,$('furnace_filter_low')?.checked,$('solar-margin')?.value,
 a?false:$('adjacent_enable')?.checked,$('adjacent_frequency')?.value,$('adjacent_width')?.value,
 c.enable_nr,c.chain_order,c.chain_enabled,c.chain_strength,c.adaptive_wide_noise,c.enable_gate,c.gate_threshold,c.gate_depth,c.gate_hold,c.gate_release,
 a?a.wet:Number($('neural-wet').value)/100,$('neural-artifact').value,$('dpdf-input-guard').checked,$('neural-buffer').value,$('neural-block').value,
 adaptiveVadConfig(),c.gain,c.level_match,c.conventional_rms_mode,c.lufs_target,c.audible_target_enabled,c.audible_target_db,live.outputBoostCurrent
 ]);
}
function renderOutputContrast(result){
 const txt=$('snr-text'),bar=$('snr-bar'),track=$('snr-track'),bg=$('output-background-text');
 if(!txt||!bar||!track)return;
 const valid=Number.isFinite(result?.snr),v=valid?Math.max(-30,Math.min(30,result.snr)):null;
 txt.textContent=valid?(v>0?'+':'')+v.toFixed(1)+' dB':'—';
 txt.title=result?.state||'no output';
 bar.style.width=valid?((v+30)/60*100).toFixed(1)+'%':'0%';
 bar.dataset.level=!valid?'idle':v<-6?'low':v<10?'mid':'high';
 if(valid)track.setAttribute('aria-valuenow',v.toFixed(1));else track.removeAttribute('aria-valuenow');
 track.setAttribute('aria-valuetext',txt.title);
 if(bg)bg.textContent=Number.isFinite(result?.backgroundDb)?'Background reference: '+result.backgroundDb.toFixed(1)+' dBFS'+(valid?'':' · '+txt.title):txt.title;
}
function clearSnrMeter(){
 resetCFOutputSnr();outputContrastSession=null;live.outputContrast={snr:null,backgroundDb:null,state:'no output'};
 renderOutputContrast(live.outputContrast);
}
function sampleOutputSnr(){
 if(remotePage())return;
 if(!live.playing||!live.outputSnrAnalyser||engineSwitching||engineSwitchPending){clearSnrMeter();return;}
 if(!outputContrastSession)outputContrastSession=new OutputContrastMeter(StableSnrMeter);
 const a=live.outputSnrAnalyser,db=new Float32Array(a.frequencyBinCount);a.getFloatFrequencyData(db);
 // Four-second background acquisition follows this short settling guard;
 // allow for the selected neural buffer and measured end-to-end delay.
 const lag=Number(live.delaySmoothedMs)||0,buffer=suppressionOn()&&$('live-engine').value!=='conventional'?Number($('neural-buffer').value)||0:0;
 const settle=Math.max(500,Math.max(lag,buffer)+350);
 const now=performance.now(),key=outputContrastKey();
 const temporal=outputContrastSession.observe(db,live.ctx.sampleRate/a.fftSize,Math.max(120,Number($('band_low').value)),processingHighHz(),now,key,settle);
 const cf=sampleCFOutputSnr(key,now);
 live.outputContrast=Number.isFinite(cf)?{...temporal,snr:cf,state:'CF gain-aware SNR estimate (250 ms EWMA, before output gain/limiter)'}:temporal;
 renderOutputContrast(live.outputContrast);
}
