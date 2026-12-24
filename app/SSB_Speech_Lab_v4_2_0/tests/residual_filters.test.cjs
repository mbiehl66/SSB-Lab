// Run with node --test tests/residual_filters.test.cjs
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const root=path.resolve(__dirname,'..');
function worklet(bundle){
  const processors={};
  class AudioWorkletProcessor {
    constructor(){this.messages=[];this.port={postMessage:m=>this.messages.push(structuredClone(m))};}
  }
  const context=vm.createContext({AudioWorkletProcessor,sampleRate:48000,
    registerProcessor:(name,cls)=>processors[name]=cls,Math,Float32Array,Float64Array,Uint16Array,Set,Object,Number});
  vm.runInContext(fs.readFileSync(path.join(root,'worklets',bundle),'utf8'),context);
  return processors;
}
function send(p,data){p.port.onmessage({data});}
function block(p,input,neural=false){
  const outputs=neural?[[new Float32Array(128),new Float32Array(128)],[new Float32Array(128)],[new Float32Array(128)]]:
    [[new Float32Array(128)],[new Float32Array(128)],[new Float32Array(128)]];
  p.process([[input]],outputs);return outputs;
}
function rms(x){return Math.sqrt(x.reduce((a,b)=>a+b*b,0)/x.length);}
function configured(neural=false){
  const C=neural?worklet('neural_worklet.js')['ssb-neural-monitor']:worklet('front_end_worklet.js')['ssb-front-end'];
  const p=new C({processorOptions:{engine:'dpdfnet'}});
  send(p,{type:neural?'frontParameters':'parameters',params:{enable_bandpass:false,enable_blanker:false,enable_notch:true,notch:1,furnace_detector:true}});
  send(p,{type:neural?'frontNotches':'notches',notches:[
    {kind:'solar',freq:1700,width:12,depth:1},{kind:'furnace',freq:1100,width:20,depth:1},
    {kind:'tone',freq:2200,width:15,depth:1}]});
  if(neural)send(p,{type:'activate'});
  return p;
}
test('independent capacity preserves furnace, solar, AFN and manual requests',()=>{
  const C=worklet('front_end_worklet.js')['ssb-front-end'];const p=new C();
  const items=[];
  for(const [kind,n] of [['solar',60],['furnace',48],['tone',8],['manual',1],['adjacent',1]])
    for(let i=0;i<n;i++)items.push({kind,freq:200+i*30,width:8,depth:1});
  send(p,{type:'notches',notches:items,solarComb:true});
  assert.equal(p.bank.groups.solar.length,60);assert.equal(p.bank.groups.furnace.length,48);
  assert.equal(p.bank.groups.tone.length,8);assert.equal(p.bank.groups.manual.length,1);
  assert.equal(p.bank.groups.adjacent.length,1);
});
test('causal taps attenuate furnace before solar on both receiver paths',()=>{
  for(const neural of [false,true]){
    const p=configured(neural);let f=[],s=[];
    for(let n=0;n<48000;n+=128){
      const input=Float32Array.from({length:128},(_,i)=>.2*Math.sin(2*Math.PI*1100*(n+i)/48000)+.2*Math.sin(2*Math.PI*1700*(n+i)/48000));
      const o=block(p,input,neural);
      if(n>36000){f.push(...o[1][0]);s.push(...o[2][0]);}
    }
    assert.ok(rms(f)<.16, 'furnace tap attenuates 1100 Hz');
    assert.ok(rms(s)<rms(f)*.1, 'solar tap attenuates 1700 Hz after furnace');
  }
});
test('12 kHz detector locates in-band tones and rejects aliasing',()=>{
  function peak(freq){
    const p=configured();let n=0;
    for(;n<24000;n+=128)block(p,Float32Array.from({length:128},(_,i)=>.5*Math.sin(2*Math.PI*freq*(n+i)/48000)));
    const messages=p.messages.filter(x=>x.type==='furnaceSpectrum');
    assert.ok(messages.length>=50);
    const db=messages.at(-1).db;let k=0;for(let i=1;i<db.length;i++)if(db[i]>db[k])k=i;
    return [k*12000/1024,db[k]];
  }
  const [f,a]=peak(1200),[,b]=peak(9000);
  assert.ok(Math.abs(f-1200)<12);assert.ok(b<a-45, 'anti-alias FIR suppresses 9 kHz');
});
test('retiring furnace states cannot displace another stage',()=>{
  const C=worklet('front_end_worklet.js')['ssb-front-end'];const p=new C();
  send(p,{type:'notches',notches:[{kind:'furnace',freq:1000,width:10,depth:1},{kind:'solar',freq:1500,width:8,depth:1}]});
  for(let i=0;i<100;i++)block(p,new Float32Array(128));
  send(p,{type:'notches',notches:[{kind:'furnace',freq:1100,width:10,depth:1},{kind:'solar',freq:1500,width:8,depth:1}]});
  assert.equal(p.bank.groups.furnace.length,2);assert.equal(p.bank.groups.solar.length,1);
  for(let i=0;i<100;i++)block(p,new Float32Array(128));
  send(p,{type:'notches',notches:[{kind:'furnace',freq:1100,width:10,depth:1},{kind:'solar',freq:1500,width:8,depth:1}]});
  assert.equal(p.bank.groups.furnace.length,1);
});
test('browser connects detector analysers to causal worklet outputs',()=>{
  const html=fs.readFileSync(path.join(root,'ssb/interface/interface.html'),'utf8');
  assert.match(html,/node\.connect\(live\.combAnalyser,1,0\)/);
  assert.match(html,/node\.connect\(live\.notchAnalyser,2,0\)/);
  assert.doesNotMatch(html,/source\.connect\(live\.notchAnalyser\);source\.connect\(live\.combAnalyser\)/);
  assert.match(html,/numberOfOutputs:3,outputChannelCount:\[2,1,1\]/);
  assert.match(html,/numberOfOutputs:3,outputChannelCount:\[1,1,1\]/);
});
test('a held solar tooth does not jump to a nearby unverified peak',()=>{
  const Solar=require('../ssb/interference/solar_comb.js'),t=new Solar();
  t.scans=100;t.lastLock={spacing:60,anchor:0,seen:100};
  t.tracks=[{id:1,freq:1200,width:5,score:20,jitter:0,hits:20,age:20,missed:0,verified:true}];
  const hz=48000/32768,db=new Float32Array(16384).fill(-120);
  db[Math.round(1212/hz)]=-60;
  const q=t.update(db,hz,250,2950,14);
  assert.equal(q.notches.length,1);
  assert.equal(q.notches[0].freq,1200);
});
