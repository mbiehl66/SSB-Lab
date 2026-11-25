/* Execute unchanged generated DSP bundles without a browser. JSON-lines IPC. */
'use strict';
const readline=require('node:readline');
const {create,send,drain,encode,decode}=require('./worklet_host.js');
const TrackingBank=require('./tracking_bank.js');
const OutputStage=require('./output_stage.js');
const kind=process.argv[2];
if(!['front','conventional','dpdfnet'].includes(kind))throw Error('Invalid engine');
const neural=kind==='dpdfnet';
let dsp,front,config,tracker,trackerResult,signalMode,output,monitor;
function bank(){return neural?dsp.front:front||dsp;}
function notches(list){
 const chosen=(config.auto_notch?list.slice(0,1):list).concat(config.adjacent_notches||[]);
 send(front||dsp,{type:neural?'frontNotches':'notches',notches:chosen,solarComb:!!(config.solar||config.furnace||config.solarComb)});
}
function reset(mode=config.signal_mode||'ssb'){
 signalMode=mode;
 dsp=neural?create('neural_worklet.js','ssb-neural-monitor',{engine:'dpdfnet',packetMs:config.dpdf_packet_ms,bufferMs:config.dpdf_buffer_ms}):
  create(kind==='front'?'front_end_worklet.js':'live_worklet.js',kind==='front'?'ssb-front-end':'ssb-live-dsp');
 front=kind==='conventional'&&config.separate_front?create('front_end_worklet.js','ssb-front-end'):null;
 if(front)send(front,{type:'parameters',params:config.params});
 send(dsp,{type:neural?'frontParameters':'parameters',params:front?{...config.params,enable_blanker:false,enable_notch:false,enable_bandpass:false}:config.params});
 notches(config.notches||[]);
 if(neural){
  send(dsp,{wet:.95,artifactMode:'mild',dpdfInputGuard:false,...config.dpdf_settings,type:'settings'});
  // Only an explicitly calibrated checkpoint lag may override the original
  // adaptive correlation. It is not a universal model constant.
  if(config.dpdf_lag_samples!=null){dsp.lagSamples=dsp.previousLag=config.dpdf_lag_samples;dsp.alignNext=Infinity;}
  send(dsp,{type:'activate'});
 }
 tracker=new TrackingBank(config);trackerResult=null;monitor=null;
 output=config.output!==null&&config.output!==undefined?new OutputStage(config,kind):null;
 // Experimental virtual startup clock: preserve the baseline state without
 // actually transmitting the extra initial silence. VAD off, fixed band.
 if(neural&&signalMode==='ssb'&&config.reference_buffer_ms!=null){
  const extra=Math.round(48*(config.reference_buffer_ms-config.dpdf_buffer_ms));
  if(!Number.isInteger(extra)||extra<0||extra>7200||(config.vad&&!config.clocked_vad))throw Error('Invalid experimental startup clock');
  const target=dsp.bypass?0:dsp.wet,alpha=1-Math.exp(-1/(dsp.fs*.015));
  for(let i=0;i<extra;i++)dsp.mix+=(target-dsp.mix)*alpha;
  if(output){for(let i=0;i<extra;i+=128){const z=new Float32Array(Math.min(128,extra-i));output.process(z,z,new Float32Array(z.length));}output.takeFrames();}
 }

}
function applyTrackedNotches(result){trackerResult=result;notches(config.auto_notch?(result?.notches||[]).slice(0,1):result?.notches||[]);}
function scan(kind,db){applyTrackedNotches(tracker.scan(kind,db));}
function handle(m){
 if(m.op==='init'){config=m.config;reset();return {ok:true};}
 if(!dsp)throw Error('Engine not initialized');
 if(m.op==='reset'){reset(m.signal_mode);return {ok:true};}
 if(m.op==='levels'){
  config.params={...config.params,nr:m.nr,chain_strength:m.chain_strength};
  if(kind==='conventional')send(dsp,{type:'parameters',params:{nr:m.nr,chain_strength:m.chain_strength}});
  if(output)send(output.p,{type:'settings',gain:m.gain});
  config.output={...config.output,gain:m.gain};return {ok:true};
 }
 if(m.op!=='audio')throw Error('Invalid operation');
 const x=decode(m.pcm);if(x.length>1024)throw Error('Invalid PCM block');
 const y=new Float32Array(x.length),ref=new Float32Array(x.length),out=new Float32Array(x.length),chunks=[];
 const nextMode=m.signal_mode||signalMode;
 if(!['ssb','digital'].includes(nextMode))throw Error('Invalid signal mode');
 if(nextMode!==signalMode){
  if(neural||output)reset(nextMode);
  else{signalMode=nextMode;tracker=new TrackingBank(config);trackerResult=null;}
  if(config.auto_notch||config.solar||config.furnace)bank().notches=[];
 }
 if((signalMode==='ssb'||config.separate_front)&&Object.prototype.hasOwnProperty.call(m,'tracker_update'))applyTrackedNotches(m.tracker_update);
 if(neural&&signalMode==='ssb')for(const r of m.results||[])send(dsp,{type:'result',start:r.start,audio:decode(r.pcm)});
 if(signalMode==='ssb'&&Object.prototype.hasOwnProperty.call(m,'vad_decision')){
  const r=m.vad_decision;
  if(output)output.decision(r);
  if(kind==='conventional')send(dsp,{type:'vad_guidance',enabled:r?.agreement_fraction!==undefined,agreement:r?.agreement_fraction||0});
 }
 if(output&&signalMode==='ssb')output.evidence(m.qso_evidence,m.qso_failed);
 const scans=(signalMode==='ssb'||config.separate_front)?(m.scans||[]):[];let offset=0;
 function render(end){while(offset<end){
  const n=Math.min(offset+128,end),a=x.subarray(offset,n),b=y.subarray(offset,n),r=ref.subarray(offset,n),z=out.subarray(offset,n);
  if(neural&&signalMode==='digital'){for(let i=0;i<a.length;i++)b[i]=dsp.front.tick(a[i]);r.set(b);}
  else{
   let input=a;
   if(front){input=new Float32Array(a.length);front.process([[a]],[[input]]);drain(front);}
   dsp.process([[input]],[[b,r]]);if(kind==='front')r.set(b);
  }
  for(const e of drain(dsp)){
   if(e.type==='chunk')chunks.push({start:e.start,pcm:encode(new Float32Array(e.audio))});
   if(e.type==='monitor'||e.type==='meter'){monitor=e;if(neural&&config.dpdf_lag_samples!=null)monitor.alignment_source='configured checkpoint lag';}
  }
  if(output&&signalMode==='ssb')output.process(b,r,z);else z.set(b);
  offset=n;
 }}
 for(const [at,k,db] of scans){if(!Number.isInteger(at)||at<offset||at<=0||at>x.length)throw Error('Invalid spectrum offset');render(at);scan(k,db);}
 render(x.length);
 return {ok:true,pcm:encode(out),tracker:trackerResult,active_notches:bank().notches.length,chunks,monitor,output_meter:output?.meter||null,vad_frames:output?.takeFrames()||[],qso_packets:output?.takeQsoPackets()||[],scheduler_monitor:config.clocked_vad&&neural?{latePackets:dsp.latePackets,lateSamples:dsp.lateSamples,missingSamples:dsp.missingSamples,playedSamples:dsp.playedSamples,dropoutRuns:dsp.dropoutRuns,receivedPackets:dsp.receivedPackets,checked:dsp.checked,missing:dsp.misses}:null};
}
readline.createInterface({input:process.stdin,crlfDelay:Infinity}).on('line',line=>{
 try{process.stdout.write(JSON.stringify(handle(JSON.parse(line)))+'\n');}
 catch(e){process.stdout.write(JSON.stringify({ok:false,error:String(e)})+'\n');}
});
