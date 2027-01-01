// The WebAssembly loops must give the samples of the JavaScript loops, which
// stay in use where WebAssembly is missing.
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),crypto=require('node:crypto');
const root=path.join(__dirname,'..'),read=f=>fs.readFileSync(path.join(root,f),'utf8');
const files={'ssb-front-end':'front_end','ssb-live-dsp':'live','ssb-neural-monitor':'neural','ssb-output-rms':'output','ssb-if-auto':'if_demod','pcm-source':'pcm_source'};
function make(name,wasm,messages=[],processorOptions={}){
 let P;const sent=[],context={sampleRate:48000,registerProcessor:(_,p)=>{P=p;},
  AudioWorkletProcessor:class{constructor(){this.port={postMessage:m=>sent.push(m),start(){}};}}};
 if(!wasm)context.WebAssembly=undefined;
 vm.runInNewContext(read(`worklets/${files[name]}_worklet.js`),context);
 const p=new P({processorOptions});p.sent=sent;for(const data of messages)p.port.onmessage({data});return p;
}
const pair=(...a)=>[make(a[0],true,...a.slice(1)),make(a[0],false,...a.slice(1))];
const block=()=>[new Float32Array(128),new Float32Array(128)];
const random=(seed=>()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/2147483648-1;})(7);
// Voice-like tones with pauses, noise, short pulses with ringing and broadband bursts.
function radio(n){
 const t=n/48000,pulse=n%9601,burst=n%31013;
 return .01*random()+(Math.sin(2*Math.PI*1.3*t)>0?.12*Math.sin(2*Math.PI*650*t)*(.5+.5*Math.sin(2*Math.PI*4*t))+.05*Math.sin(2*Math.PI*1700*t):0)
  +(pulse<200?.8*Math.exp(-pulse/40)*Math.cos(pulse*.35):0)+(burst<400&&t>1?.3*random():0);
}
function same(a,b,seconds,{signal=radio,at=()=>{},tolerance=0,channels=1}={}){
 let worst=0,n=0,loudest=0;const difference=(x,y)=>{for(let i=0;i<128;i++){worst=Math.max(worst,Math.abs(x[i]-y[i]));loudest=Math.max(loudest,Math.abs(x[i]));assert.ok(Number.isFinite(x[i]));}};
 for(let k=0;k<375*seconds;k++){
  for(const p of [a,b])at(p,k);
  const input=Array.from({length:channels},()=>new Float32Array(128));for(let i=0;i<128;i++){const v=signal(n++);for(const c of input)c[i]=v;}
  const x=[block(),block(),block()],y=[block(),block(),block()];
  a.process([input],x);b.process([input],y);
  for(let o=0;o<3;o++)for(let c=0;c<2;c++)difference(x[o][c],y[o][c]);
 }
 assert.ok(loudest>.01,'there was a signal');assert.ok(worst<=tolerance,`largest difference ${worst}`);
}
const send=(p,data)=>p.port.onmessage({data});
const front={enable_bandpass:true,enable_blanker:true,enable_notch:true,band_low:200,band_high:2900,band_order:4,blank_threshold:11,blank_max_ms:2,blanker_mode:'v3',notch:.9,notch_width:8};
const comb=shift=>[...Array.from({length:12},(_,i)=>({freq:120*(i+2)+shift,width:6,depth:.8,kind:'furnace'})),{freq:1000+shift,width:20,kind:'manual'},{freq:777,depth:.5}];

test('the embedded module belongs to kernel.c',()=>{
 const digest=crypto.createHash('sha256').update(fs.readFileSync(path.join(root,'ssb/kernel/kernel.c'))).digest('hex');
 assert.ok(read('ssb/kernel/kernel_wasm.js').includes(digest),'run ssb/kernel/build_kernel.py, then build_worklets.py');
});
test('the processors use the module when they can',()=>{
 for(const name of ['ssb-if-auto','ssb-live-dsp','ssb-neural-monitor','ssb-output-rms']){assert.ok(make(name,true).kernel,name);assert.equal(make(name,false).kernel,null,name);}
 assert.ok(make('ssb-front-end',true).receiver);assert.equal(make('ssb-front-end',false).receiver,null);
});
for(const mode of ['v3','classic'])test(`receive filters: ${mode} blanker, moving notches and 8th order`,()=>{
 const [a,b]=pair('ssb-front-end',[{type:'parameters',params:{...front,blanker_mode:mode}}]);
 same(a,b,6,{at:(p,k)=>{
  if(k%200===50)send(p,{type:'notches',notches:comb(k/100)});
  if(k===900)send(p,{type:'notches',notches:[]});
  if(k===1000)send(p,{type:'parameters',params:{band_order:8,band_high:2400}});
  if(k===1500)send(p,{type:'parameters',params:{band_order:4}});
  if(k===1700)send(p,{type:'resetBlanker'});
  if(k===1900)send(p,{type:'parameters',params:{enable_blanker:false,enable_notch:false,enable_bandpass:false}});
 }});
 assert.ok(a.sent.some(m=>m.impulses>0),'the blanker worked');
 assert.deepEqual(JSON.stringify(a.sent),JSON.stringify(b.sent));
});
test('furnace spectrum',()=>{
 const [a,b]=pair('ssb-front-end',[{type:'parameters',params:{...front,furnace_detector:true}}]);same(a,b,1);
 const spectra=p=>p.sent.filter(m=>m.type==='furnaceSpectrum');
 assert.equal(spectra(a).length,125);assert.equal(spectra(b).length,125);
 a.furnaceSpectrum.db.forEach((v,i)=>assert.ok(Math.abs(v-b.furnaceSpectrum.db[i])<1e-3));
});
const cf={enable_blanker:false,enable_bandpass:false,enable_notch:false,enable_nr:true,chain_order:['spectral'],chain_enabled:{spectral:true},chain_strength:{spectral:.4}};
test('CF: levels, guidance, Contest, zero delay, gate, trial options and bypass',()=>{
 const [a,b]=pair('ssb-live-dsp',[{type:'parameters',params:cf}]),set=(p,params,bypass)=>send(p,{type:'parameters',params,bypass});
 same(a,b,12,{at:(p,k)=>{
  if(k===300)set(p,{chain_strength:{spectral:1}});
  if(k%30===0)send(p,{type:'vad_guidance',enabled:k>600&&k<900,agreement:.9});
  if(k===1000)set(p,{low_latency:true});
  if(k===1400)set(p,{fast_path:true});
  if(k===1600)set(p,{fast_path:false});
  if(k===1800)set(p,{low_latency:false});
  if(k===2200)set(p,{enable_gate:true,gate_threshold:-30});
  if(k===2500)set(p,{enable_gate:false,mvdr_candidate:true,mvdr_level:8});
  if(k===2800)set(p,{mvdr_candidate:false,enable_bandpass:true});
  if(k===3100)set(p,{enable_bandpass:false,enable_nr:false});
  if(k===3400)set(p,{enable_nr:true});
  if(k===3700)send(p,{type:'mix',wet:.5});
  if(k===4000)set(p,{},true);
 }});
 assert.deepEqual(JSON.stringify(a.sent),JSON.stringify(b.sent));
});
test('CF still plays after 13 hours',()=>{
 const p=make('ssb-live-dsp',true,[{type:'parameters',params:cf}]);p.samples=2**31+2**21;let peak=0,n=0;
 for(let k=0;k<200;k++){const out=block();p.process([[Float32Array.from({length:128},()=>.1*Math.sin(n++*.1))]],[out]);for(const v of out[0])peak=Math.max(peak,Math.abs(v));}
 assert.ok(peak>.05);
});
test('output: gain, gate, limiter, band limit and return to the digital output',()=>{
 const base={type:'settings',fixedOutput:true,lufsTarget:false,match:false,mode:'speech',gain:2,finalBandLow:200,finalBandHigh:2900,finalBandOrder:4,vadEnabled:false,gateVadEnabled:false};
 const [a,b]=pair('ssb-output-rms',[base]);
 same(a,b,10,{channels:2,at:(p,k)=>{
  if(k===400)send(p,{...base,gateEnabled:true,gateThreshold:-30,gateDepth:20});
  if(k===900)send(p,{...base,gateEnabled:false,gain:8});
  if(k===1300)send(p,{...base,finalBandOrder:8,finalBandHigh:2400});
  if(k===1700)send(p,{...base,finalBandOrder:4});
  if(k===2000)send(p,{type:'fade',target:0,ms:80});
  if(k===2100)send(p,{type:'fade',target:1,ms:80});
  if(k===2300)send(p,{...base,bypass:true});
  if(k===2600)send(p,{...base,fixedOutput:false,match:true,lufsTarget:true});
  if(k===3200)send(p,base);
 }});
 assert.deepEqual(JSON.stringify(a.sent),JSON.stringify(b.sent));
});
test('output recovers from invalid samples',()=>{
 const [a,b]=pair('ssb-output-rms',[{type:'settings',fixedOutput:true,lufsTarget:false}]);
 same(a,b,2,{signal:n=>n%9000===0?NaN:n%9000===5?Infinity:radio(n)});
});
test('neural engine: packets, late and missing results, alignment and mixing',()=>{
 const make2=pair('ssb-neural-monitor',[{type:'activate'},{type:'frontParameters',params:front},{type:'frontNotches',notches:comb(0)}],{bufferMs:240,packetMs:40,engine:'dpdfnet'});
 for(const p of make2){
  p.packets=[];p.waiting=[];
  send(p,{type:'transport-port',port:{postMessage:m=>{if(m.type!=='chunk')return;const audio=new Float32Array(m.audio);p.packets.push(audio);p.waiting.push({start:m.start,audio});}}});
 }
 const settings=(p,o)=>send(p,{type:'settings',wet:.9,bypass:false,artifactMode:'mild',dpdfInputGuard:true,...o});
 same(...make2,8,{at:(p,k)=>{
  if(k===0)settings(p,{});
  // The model's results arrive 100 ms later, 5 ms delayed in themselves; some are lost or late.
  while(p.waiting.length>2){
   const w=p.waiting.shift(),i=Math.round(w.start/1920);if(i%17===9)continue;
   const last=p.tail||new Float32Array(240),audio=new Float32Array(1920);audio.set(last);audio.set(w.audio.subarray(0,1680),240);p.tail=w.audio.slice(1680);
   p.receiveNeuralResult({start:i%23===5?w.start-14000:w.start,audio:audio.buffer});
  }
  if(k===1500)settings(p,{artifactMode:'strong',wet:.6});
  if(k===1900)settings(p,{artifactMode:'off',dpdfInputGuard:false});
  if(k===2300)settings(p,{bypass:true});
  if(k===2500)settings(p,{});
  if(k===2600)send(p,{type:'resetBlanker'});
 }});
 const [a,b]=make2;assert.equal(a.packets.length,200);
 a.packets.forEach((x,i)=>assert.deepEqual(Buffer.from(x.buffer),Buffer.from(b.packets[i].buffer)));
 assert.ok(a.missingSamples>0);
 assert.equal(JSON.stringify(a.sent),JSON.stringify(b.sent));
});
test('unfiltered sound is mixed in with exactly the delay of the DPDF model, from the start and on weak signals',()=>{
 // A model that only delays: any other alignment gives the voice a second time.
 for(const p of pair('ssb-neural-monitor',[{type:'activate'},{type:'settings',wet:.8,bypass:false,artifactMode:'off'}],{bufferMs:240,packetMs:40,engine:'dpdfnet'})){
  const delay=2654,sent=[],out=[],dry=[];let line=new Float32Array(delay);
  p.sendPacket=function(a){const all=new Float32Array(delay+1920);all.set(line);all.set(a,delay);line=all.slice(1920);sent.push(...a);
   this.receiveNeuralResult({start:this.samples-1920,audio:all.slice(0,1920).buffer});this.packetIndex=0;};
  for(let k=0;k<1500;k++){const o=[block(),block(),block()];const x=new Float32Array(128);for(let i=0;i<128;i++)x[i]=.002*random();p.process([[x]],o);out.push(...o[0][0]);dry.push(...o[0][1]);}
  let worst=0;const d=delay+p.delay;for(let i=d;i<out.length;i++)worst=Math.max(worst,Math.abs(out[i]-sent[i-d]),Math.abs(dry[i]-sent[i-d]));
  assert.ok(worst<1e-9,`difference ${worst}`);
 }
});
test('IF decoder: audio, 12 kHz IF, both sidebands and the way back',()=>{
 const [a,b]=pair('ssb-if-auto');
 same(a,b,7,{tolerance:1e-7,signal:n=>n<96000||n>240000?radio(n):.01*random()+.1*Math.sin(2*Math.PI*(n<168000?13000:11000)*n/48000),at:(p,k)=>{if(k===1312)send(p,{type:'sideband',side:'lsb'});if(k===1000)send(p,{type:'carrier',hz:11950});}});
 assert.equal(JSON.stringify(a.sent),JSON.stringify(b.sent));assert.ok(a.sent.some(m=>m.mode==='if'));
});
