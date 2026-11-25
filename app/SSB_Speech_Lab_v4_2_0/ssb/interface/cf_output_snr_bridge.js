// Independent advisory CF estimate. Never used by the input controller.
let cfOutputEpoch=0,cfOutputSession=null,cfOutputTelemetry=null;
function resetCFOutputSnr(){
 cfOutputSession=null;cfOutputTelemetry=null;cfOutputEpoch++;
 live.node?.port.postMessage({type:'cf_snr_config',enabled:false,epoch:cfOutputEpoch});
}
function noteCFOutputSnr(msg){cfOutputTelemetry=msg?.cf_snr?{...msg.cf_snr,at:performance.now()}:null;}
function sampleCFOutputSnr(key,now){
 const p=adaptiveCF(liveParams()),order=p.chain_order||[],enabled=order.filter(k=>p.chain_enabled?.[k]&&Number(p.chain_strength?.[k])>0);
 const use=live.playing&&appMode==='ssb'&&listeningMode!=='contest'&&suppressionOn()&&$('live-engine').value==='conventional'&&live.activeEngine==='conventional'&&p.enable_nr&&!p.enable_gate&&enabled.length>0&&live.preCFSnrAnalyser&&live.node&&live.ctx?.sampleRate===48000;
 if(!use){if(cfOutputSession)resetCFOutputSnr();return null;}
 if(!cfOutputSession||cfOutputSession.key!==key){
  cfOutputEpoch++;cfOutputTelemetry=null;
  cfOutputSession={key,epoch:cfOutputEpoch,meter:new StableSnrMeter(),settleUntil:now+500};
  live.node.port.postMessage({type:'cf_snr_config',enabled:true,epoch:cfOutputEpoch,low:Math.max(120,Number($('band_low').value)),high:processingHighHz()});
 }
 const s=cfOutputSession;if(now<s.settleUntil)return null;
 const a=live.preCFSnrAnalyser,db=new Float32Array(a.frequencyBinCount);a.getFloatFrequencyData(db);
 const pre=s.meter.observe(db,live.ctx.sampleRate/a.fftSize,Math.max(120,Number($('band_low').value)),processingHighHz(),now);
 const m=cfOutputTelemetry;
 if(!m||m.epoch!==s.epoch||now-m.at<0||now-m.at>250||!Number.isFinite(pre.snr)||pre.snr< -12||!Number.isFinite(m.snr))return null;
 return Math.max(-20,Math.min(30,m.snr));
}
