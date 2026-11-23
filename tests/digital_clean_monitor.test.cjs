/* Verify Digital audio bypasses speech AGC, compression and peak enhancement.
 * Verify mode changes and restarting live input restore the intended route. */
const test=require('node:test'),assert=require('node:assert/strict'),
 vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,
 '../app/SSB_Speech_Lab_v4_2_0/ssb/interface/js/live_audio_graph.js'),'utf8');
const a=src.indexOf('function syncDigitalMonitorAudio(){');
const z=src.indexOf('async function livePrepareAudio(){',a);
assert.ok(a>0&&z>a,'Missing live clean-monitor mode switch');
const mk=()=>({gain:{value:0,setTargetAtTime(value,time,tau){this.value=value;this.time=time;this.tau=tau;}}});
function fixture(mode='digital',source='usb'){
 const live={ctx:{currentTime:3},sourceMode:source,ifNode:{},
   speechMonitorGain:mk(),digitalMonitorGain:mk()};
 const ctx={live,appMode:mode};
 vm.runInNewContext(src.slice(a,z),ctx);
 return {live,ctx};
}
test('Digital live IF bypasses speech output while retaining quiet clean audio',()=>{
 const {live,ctx}=fixture();
 ctx.syncDigitalMonitorAudio();
 assert.equal(live.speechMonitorGain.gain.value,0);
 assert.equal(live.digitalMonitorGain.gain.value,.7);
 assert.equal(live.digitalMonitorActive,true);
});
test('Returning to SSB restores speech processing and silences parallel clean tap',()=>{
 const {live,ctx}=fixture();
 ctx.syncDigitalMonitorAudio();
 ctx.appMode='ssb';ctx.syncDigitalMonitorAudio();
 assert.equal(live.speechMonitorGain.gain.value,1);
 assert.equal(live.digitalMonitorGain.gain.value,0);
 assert.equal(live.digitalMonitorActive,false);
});
test('Digital file and absent IF input use existing monitored output, not silence',()=>{
 for(const source of ['file','usb']){
  const {live,ctx}=fixture('digital',source);
  if(source==='usb')live.ifNode=null;
  ctx.syncDigitalMonitorAudio();
  assert.equal(live.speechMonitorGain.gain.value,1);
  assert.equal(live.digitalMonitorGain.gain.value,0);
 }
});
test('graph routes both paths through one final analyser/mute and no duplicate speaker connection',()=>{
 assert.match(src,/live\.matchLimiter\.connect\(live\.speechMonitorGain\)/);
 assert.match(src,/live\.speechMonitorGain\.connect\(live\.finalAnalyser\)/);
 assert.match(src,/live\.digitalMonitorGain\.connect\(live\.finalAnalyser\)/);
 assert.match(src,/live\.ifNode\.connect\(live\.digitalMonitorGain\)/);
 assert.match(src,/live\.finalAnalyser\.connect\(live\.muteGain\)/);
 assert.doesNotMatch(src,/live\.matchLimiter\.connect\(live\.finalAnalyser\)/);
});
