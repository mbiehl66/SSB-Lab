// Processors must end when retired, and must not slow down in silence.
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const root=path.join(__dirname,'..');
const files={'ssb-front-end':'worklets/front_end_worklet.js','ssb-live-dsp':'worklets/live_worklet.js','ssb-neural-monitor':'worklets/neural_worklet.js',
 'ssb-output-rms':'worklets/output_worklet.js','pcm-source':'worklets/pcm_source_worklet.js','ssb-if-auto':'ssb/radio/ic7300/if_demod_worklet.js'};
function make(name){
 let P;
 vm.runInNewContext(fs.readFileSync(path.join(root,files[name]),'utf8'),{sampleRate:48000,registerProcessor:(_,p)=>{P=p;},
  AudioWorkletProcessor:class{constructor(){this.port={postMessage(){},start(){}};}}});
 return new P({processorOptions:{bufferMs:240,packetMs:40,engine:'dpdfnet'}});
}
const block=()=>[new Float32Array(128),new Float32Array(128)];
for(const name of Object.keys(files))test(name+' ends when it is stopped',()=>{
 const p=make(name),x=new Float32Array(128).fill(.01);
 assert.equal(p.process([[x]],[block(),block(),block()]),true);
 p.port.onmessage({data:{type:'stop'}});
 assert.equal(p.process([[x]],[block(),block(),block()]),false);
});
test('the page stops every processor it replaces',()=>{
 const ui=fs.readFileSync(path.join(root,'ssb/interface/interface.html'),'utf8');
 const a=ui.indexOf('function retireWorklet('),b=ui.indexOf('function closeNeuralStream(',a);
 const sent=[],node={disconnect(){sent.push('disconnect');},port:{postMessage:m=>sent.push(m.type),close(){sent.push('close');}}};
 new Function('fetch',ui.slice(a,b)+'\nreturn stopNeuralSession;')(async()=>{})(null,node);
 assert.deepEqual(sent,['stop','disconnect']);
 assert.match(ui,/retireWorklet\(live\.usbSource\)/);assert.match(ui,/retireWorklet\(live\.ifNode\)/);
});
// Subnormal numbers in the recursive filters are what makes silence expensive.
function subnormals(o,seen=new Set()){
 if(!o||typeof o!=='object'||seen.has(o))return 0;seen.add(o);let n=0;
 for(const v of ArrayBuffer.isView(o)?[]:Object.values(o))n+=typeof v==='number'?(v!==0&&Math.abs(v)<2.3e-308):subnormals(v,seen);
 return n;
}
for(const name of ['ssb-front-end','ssb-live-dsp','ssb-output-rms'])test(name+' keeps its filters out of the subnormal range in silence',()=>{
 const p=make(name);let n=0;
 const run=(seconds,level)=>{for(let i=0;i<375*seconds;i++){const x=Float32Array.from({length:128},()=>level*Math.sin(n++*.13));p.process([[x,x]],[block(),block(),block()]);}};
 run(1,.1);for(let s=0;s<8;s++){run(1,0);assert.equal(subnormals(p),0,'after '+(s+1)+' s');}
});
test('silence from the radio stays inaudible and signals pass unchanged',()=>{
 const p=make('pcm-source'),x=Float32Array.from({length:1024},(_,i)=>.1*Math.sin(i*.1)+.001);
 for(let k=0;k<4;k++)p.port.onmessage({data:{type:'pcm',buffer:x.slice().buffer}});
 const got=[];for(let i=0;i<8;i++){const o=block();p.process([],[o]);got.push(...o[0]);}
 assert.deepEqual(got,[...x]);
 for(let i=0;i<40;i++)p.process([],[block()]);
 const o=block();p.process([],[o]);assert(o[0].every(v=>Math.abs(v)<=1e-9)&&o[0].some(v=>v!==0));
});
