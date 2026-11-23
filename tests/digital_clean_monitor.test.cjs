/* Digital monitor must retain the radio front-end filters and optionally
 * the selected suppressor, without sending CW to speech RMS gain/limiter. */
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const root=path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0');
const src=fs.readFileSync(path.join(root,'ssb/interface/js/live_audio_graph.js'),'utf8');
const a=src.indexOf('function ensureDigitalDryConnection(){');
const z=src.indexOf('async function livePrepareAudio(){',a);
assert.ok(a>0&&z>a,'missing clean receiver/suppressed monitor route');
const G=()=>({gain:{value:0,setTargetAtTime(v){this.value=v;}}});
function fixture({mode='digital',sourceMode='usb',engine='conventional',suppressed=false,nr=false}={}){
 const links=[],disconnected=[];
 const mkNode=name=>({name,connect(to){links.push([name,to.name||'splitter']);},
   disconnect(to){disconnected.push([name,to.name||'splitter']);}});
 const node=mkNode('conventional'),neural=mkNode('neural'),front=mkNode('front');
 const live={
  ctx:{currentTime:10},sourceMode,activeEngine:engine,ifNode:{},
  frontNode:front,node,neuralNode:neural,digitalDryConnected:false,
  speechMonitorGain:G(),digitalMonitorGain:G(),digitalDryGain:G(),
  digitalNoiseGain:G(),digitalNoiseSplitter:{name:'splitter'},
 };
 const elems={'live-engine':{value:engine},'enable_nr':{checked:nr}};
 const ctx={live,appMode:mode,suppressionOn:()=>suppressed,$:k=>elems[k]};
 vm.runInNewContext(src.slice(a,z),ctx);
 return {live,ctx,links,disconnected,elems};
}
test('Digital with suppression off plays receiver bandpass/blanker/notch, no speech AGC',()=>{
 const {live,ctx,links}=fixture();
 ctx.ensureDigitalDryConnection();
 ctx.syncDigitalMonitorAudio();
 assert.equal(live.digitalDryGain.gain.value,1);
 assert.equal(live.digitalNoiseGain.gain.value,0);
 assert.equal(live.digitalMonitorGain.gain.value,.7);
 assert.equal(live.speechMonitorGain.gain.value,0);
 assert.equal(live.digitalMonitorSuppressed,false);
 assert.equal(links.filter(x=>x[0]==='front').length,1);
});
test('front-end connection is established only once and rebuilt after stop',()=>{
 const {live,ctx,links}=fixture();
 ctx.ensureDigitalDryConnection();ctx.ensureDigitalDryConnection();
 assert.equal(links.filter(x=>x[0]==='front').length,1);
 live.digitalDryConnected=false;
 ctx.ensureDigitalDryConnection();
 assert.equal(links.filter(x=>x[0]==='front').length,2);
});
test('Conventional broadband noise suppression actually reaches the Digital speaker',()=>{
 const {live,ctx}=fixture({suppressed:true,nr:true});
 ctx.syncDigitalMonitorAudio();
 assert.equal(live.digitalDryGain.gain.value,0);
 assert.equal(live.digitalNoiseGain.gain.value,1);
 assert.equal(live.digitalMonitorSuppressed,true);
 assert.equal(live.digitalNoiseSource,live.node);
 assert.equal(live.speechMonitorGain.gain.value,0);
});
test('Disabling broadband NR keeps the receiver bandpass and interference filters',()=>{
 const {live,ctx,elems}=fixture({suppressed:true,nr:true});
 ctx.syncDigitalMonitorAudio();
 elems.enable_nr.checked=false;ctx.syncDigitalMonitorAudio();
 assert.equal(live.digitalDryGain.gain.value,1);
 assert.equal(live.digitalNoiseGain.gain.value,0);
});
test('Neural engine is optional and never routed through speech compressor',()=>{
 const {live,ctx,links,disconnected,elems}=fixture({suppressed:true,nr:false});
 ctx.syncDigitalMonitorAudio();
 elems['live-engine'].value='dpdfnet';live.activeEngine='dpdfnet';
 ctx.syncDigitalMonitorAudio();
 assert.equal(live.digitalNoiseSource,live.neuralNode);
 assert.equal(live.digitalNoiseGain.gain.value,1);
 assert.ok(links.some(x=>x[0]==='neural'));
 assert.ok(disconnected.some(x=>x[0]==='conventional'));
 assert.equal(live.speechMonitorGain.gain.value,0);
});
test('SSB and file monitoring restore their normal output path',()=>{
 for(const [mode,sourceMode] of [['ssb','usb'],['digital','file']]){
  const {live,ctx}=fixture({mode,sourceMode,suppressed:true,nr:true});
  ctx.syncDigitalMonitorAudio();
  assert.equal(live.speechMonitorGain.gain.value,1);
  assert.equal(live.digitalMonitorGain.gain.value,0);
  assert.equal(live.digitalDryGain.gain.value,0);
  assert.equal(live.digitalNoiseGain.gain.value,0);
 }
});
test('graph sources confirm DSP choices and raw pre-suppressor decoder feed',()=>{
 const digital=fs.readFileSync(path.join(root,'ssb/digital/digital_ui.js'),'utf8');
 assert.match(src,/live\.frontNode\.connect\(live\.digitalDryGain\)/);
 assert.match(src,/live\.digitalNoiseSplitter\.connect\(live\.digitalNoiseGain,0\)/);
 assert.match(src,/live\.digitalNoiseGain\.connect\(live\.digitalMonitorGain\)/);
 assert.match(src,/live\.digitalDryGain\.connect\(live\.digitalMonitorGain\)/);
 assert.doesNotMatch(src,/live\.ifNode\.connect\(live\.digitalMonitorGain\)/);
 assert.match(digital,/live\.sourceMode==='usb'\?live\.ifNode:live\.source/);
});
