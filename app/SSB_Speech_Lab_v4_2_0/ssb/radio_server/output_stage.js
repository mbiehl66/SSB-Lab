/* Shared output RMS, loudness, final band limit and soft peak guards. */
'use strict';
const {create,send,drain,encode}=require('./worklet_host.js');
class OutputStage {
 constructor(config,engine){
  this.p=create('output_worklet.js','ssb-output-rms');
  this.vad=!!config.vad;this.guard=config.vad?.mode==='cnn_gru';
  const p=config.params;
  send(this.p,{type:'settings',restoreTaperDb:engine==='dpdfnet'?24:12,restoreFloor:engine==='dpdfnet'?.6:0,
   finalBandLimit:p.enable_bandpass??true,finalBandLow:p.band_low??250,finalBandHigh:p.band_high??2950,finalBandOrder:p.band_order??4,
   ...config.output,type:'settings',vadEnabled:this.vad,vadGainGuard:this.guard});
  this.enabled=this.vad;this.meter=null;this.frames=[];this.qsoPackets=[];
  if(config.qso!=null)send(this.p,{type:'settings',qsoSession:'server-qso',vadEnabled:false,vadGainGuard:false});
 }
 decision(r){
  // The tap remains enabled even when the decision expires, allowing recovery.
  // Reset evidence only, never manufacture a silence decision.
  if(!r){this.p.vadAge=this.p.fs;this.p.vadQuietSamples=0;this.p.vadInhibitGain=false;return;}
  send(this.p,{type:'vad_decision',fraction:r.speech_fraction});
 }
 process(y,ref,out){
  this.p.process([[y,ref]],[[out]]);
  for(const m of drain(this.p)){
   if(m.type==='meter')this.meter=m;
   if(m.type==='vad_audio')this.frames.push(encode(new Float32Array(m.audio)));
   if(m.type==='qso_audio')this.qsoPackets.push({sequence:m.sequence,pcm:encode(new Float32Array(m.audio))});
  }
 }
 evidence(frames,failed){if(failed)send(this.p,{type:'qso_failed',session:'server-qso'});else if(frames)send(this.p,{type:'qso_evidence',session:'server-qso',frames});}
 takeQsoPackets(){return this.qsoPackets.splice(0);}
 takeFrames(){return this.frames.splice(0);}
}
module.exports=OutputStage;
