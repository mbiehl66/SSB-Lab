// Independent input meter, also active in manual processing.
let inputSnrSession=null;
function resetInputSnr(){
 stopRawSnrVad();rawSnrRetryAt=0;inputSnrSession=null;live.inputSnrEstimate={snr:null,state:'learning'};renderInputSnr(live.inputSnrEstimate);
}
function renderInputSnr(result){
 const text=$('input-snr-text'),bar=$('input-snr-bar'),track=$('input-snr-track');if(!text||!bar||!track)return;
 const shown=result&&'displaySnr' in result?result.displaySnr:result?.snr;
 const valid=Number.isFinite(shown),v=valid?Math.max(-30,Math.min(30,shown)):null;
 text.textContent=valid?(v>0?'+':'')+v.toFixed(1)+' dB':'—';
 text.title=valid?'Estimated input SNR (500 ms power EWMA); '+(result.referenceKind==='vad'?'raw VAD-assisted noise reference':'stable noise reference'):(result?.state||'waiting for input');
 bar.style.width=valid?((v+30)/60*100).toFixed(1)+'%':'0%';bar.dataset.level=!valid?'idle':v<-6?'low':v<10?'mid':'high';
 if(valid)track.setAttribute('aria-valuenow',v.toFixed(1));else track.removeAttribute('aria-valuenow');
 track.setAttribute('aria-valuetext',text.title);
}
function sampleInputSnr(){
 if(remotePage()||!live.playing||!live.inputSnrAnalyser){resetInputSnr();return;}
 const key=[live.sourceId,live.sourceMode,live.ifMode,live.rigHz??'',effectiveIfSide(),$('band_low').value,$('band_high').value].join('|');
 if(!inputSnrSession||inputSnrSession.key!==key)inputSnrSession={key,meter:new StableSnrMeter(500)};
 const a=live.inputSnrAnalyser,db=new Float32Array(a.frequencyBinCount);a.getFloatFrequencyData(db);
 const base=inputSnrSession.meter.observe(db,live.ctx.sampleRate/a.fftSize,Math.max(120,Number($('band_low').value)),processingHighHz(),performance.now());
 ensureRawSnrVad(key);
 live.inputSnrEstimate=rawSnrCandidate(base,key);renderInputSnr(live.inputSnrEstimate);
}
