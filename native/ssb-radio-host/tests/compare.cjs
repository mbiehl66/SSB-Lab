// The Rust filters must give the sound of the application's own worklets.
// Needs the program: cargo build --release. Run with: node --test tests/compare.cjs
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),vm=require('node:vm'),{execFileSync}=require('node:child_process');
const crate=path.join(__dirname,'..'),app=path.join(crate,'../../app/SSB_Speech_Lab_v4_2_0');
const program=path.join(crate,'target/release/ssb-radio-host'+(process.platform==='win32'?'.exe':''));
function make(file){
 let P;const context={sampleRate:48000,registerProcessor:(_,p)=>{P=p;},AudioWorkletProcessor:class{constructor(){this.port={postMessage(){},start(){}};}}};
 vm.runInNewContext(fs.readFileSync(path.join(app,'worklets',file+'_worklet.js'),'utf8'),context);return new P({processorOptions:{}});
}
const block=()=>new Float32Array(128);
// The page's connections: front end -> CF (sound and reference) -> output.
function browser(input,events){
 const nodes={front:make('front_end'),cf:make('live'),output:make('output')},result=new Float32Array(input.length);let next=0;
 for(let k=0;128*k<input.length;k++){
  while(next<events.length&&events[next].at<=k){const e=events[next++];nodes[e.to].port.onmessage({data:JSON.parse(JSON.stringify(e.data))});}
  const front=[[block()],[block()],[block()]],cf=[[block(),block()]],out=[[block()],[block()]];
  nodes.front.process([[input.subarray(128*k,128*k+128)]],front);nodes.cf.process([front[0]],cf);nodes.output.process([cf[0]],out);
  result.set(out[0][0],128*k);
 }
 return result;
}
function rust(input,events){
 const folder=fs.mkdtempSync(path.join(os.tmpdir(),'ssb-compare-')),file=n=>path.join(folder,n);
 try{
  fs.writeFileSync(file('in'),Buffer.from(input.buffer));fs.writeFileSync(file('events'),JSON.stringify(events));
  const report=execFileSync(program,['render',file('in'),file('events'),file('out')],{encoding:'utf8'}).trim(),bytes=fs.readFileSync(file('out'));
  return {report,audio:new Float32Array(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.length))};
 }finally{fs.rmSync(folder,{recursive:true});}
}
// Voice-like tones with pauses, noise, short pulses with ringing and broadband bursts.
function radio(seconds){
 let seed=7;const random=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/2147483648-1;};
 return Float32Array.from({length:375*128*seconds},(_,n)=>{
  const t=n/48000,pulse=n%9601,burst=n%31013;
  return .01*random()+(Math.sin(2*Math.PI*1.3*t)>0?.12*Math.sin(2*Math.PI*650*t)*(.5+.5*Math.sin(2*Math.PI*4*t))+.05*Math.sin(2*Math.PI*1700*t):0)
   +(pulse<200?.8*Math.exp(-pulse/40)*Math.cos(pulse*.35):0)+(burst<400&&t>1?.3*random():0);
 });
}
// The settings that the page sends when it starts (sendLiveSettings).
const front={enable_blanker:true,blanker_mode:'v3',blank_threshold:11,blank_max_ms:2,enable_bandpass:true,band_low:80,band_high:3000,band_order:4,enable_notch:true,notch:.95,notch_width:8};
const cf={enable_blanker:false,enable_bandpass:false,enable_notch:false,enable_gate:false,enable_nr:true,low_latency:false,fast_path:false,chain_order:['spectral'],chain_enabled:{spectral:true,mask:false,multi:false},chain_strength:{spectral:.14444,mask:0,multi:0}};
const output={type:'settings',fixedOutput:true,gateEnabled:false,lufsTarget:false,match:false,gain:10**(6/20),bypass:false,finalBandLimit:true,finalBandLow:80,finalBandHigh:3000,finalBandOrder:4,vadEnabled:false};
const F=(at,params)=>({at,to:'front',data:{type:'parameters',params}}),C=(at,params,bypass=false)=>({at,to:'cf',data:{type:'parameters',params,bypass}}),O=(at,o)=>({at,to:'output',data:{...output,...o}});
const start=[F(0,front),C(0,cf),{at:0,to:'cf',data:{type:'mix',wet:.95}},O(0,{})];
const notches=(at,shift)=>({at,to:'front',data:{type:'notches',notches:[...Array.from({length:12},(_,i)=>({freq:120*(i+2)+shift,width:6,depth:.8,kind:'furnace'})),{freq:1000+shift,width:20,kind:'manual'},{freq:777,depth:.5}]}});
// The functions exp, pow, log10, sin and cos may differ in the last digit
// between a browser and Rust, so the samples may differ by rounding.
function compare(name,seconds,events,input=radio(seconds)){
 test(name,t=>{
  const a=browser(input,events),{audio:b,report}=rust(input,events);assert.equal(a.length,b.length);
  let worst=0,loudest=0,equal=0;for(let i=0;i<a.length;i++){assert.ok(Number.isFinite(b[i]));worst=Math.max(worst,Math.abs(a[i]-b[i]));loudest=Math.max(loudest,Math.abs(a[i]));equal+=a[i]===b[i];}
  t.diagnostic(`largest difference ${worst.toExponential(2)}, ${(100*equal/a.length).toFixed(3)}% of samples identical, Rust: ${report}`);
  assert.ok(loudest>.05,'there was a signal');assert.ok(worst<=5e-7,`largest difference ${worst}`);
 });
}
module.exports={browser,rust,start,C,F,O};
if(require.main===module||process.argv[1]===__filename){
 compare('the settings at the start of the page',10,start);
 compare('Contest and back, CF levels, bypass and zero delay',16,[...start,
  C(400,{...cf,chain_strength:{spectral:1}}),
  F(900,{...front,blanker_mode:'classic'}),C(900,{...cf,low_latency:true}),
  C(1500,{...cf,low_latency:true},true),O(1500,{bypass:true}),C(1900,{...cf,low_latency:true}),O(1900,{}),
  C(2300,{...cf,low_latency:true,fast_path:true}),C(2700,{...cf,low_latency:true}),
  F(3200,front),C(3200,cf),C(3900,{...cf,enable_nr:false}),C(4300,cf),
  {at:4600,to:'cf',data:{type:'vad_guidance',enabled:true,agreement:.9}},{at:4650,to:'cf',data:{type:'vad_guidance',enabled:true,agreement:.9}},{at:5000,to:'cf',data:{type:'mix',wet:.8}}]);
 compare('moving notches, bandwidth, 8th order, gate, volume and fades',16,[...start,
  ...[50,250,450,650,850].map(k=>notches(k,k/100)),{at:1000,to:'front',data:{type:'notches',notches:[]}},
  F(1300,{...front,band_order:8,band_low:300,band_high:2400}),O(1300,{finalBandOrder:8,finalBandLow:300,finalBandHigh:2400}),
  F(1900,front),O(1900,{}),O(2300,{gateEnabled:true,gateThreshold:-30,gateDepth:20}),O(3000,{gain:8}),
  {at:3500,to:'output',data:{type:'fade',target:0,ms:80}},{at:3600,to:'output',data:{type:'fade',target:1,ms:80}},
  {at:3800,to:'front',data:{type:'resetBlanker'}},F(4300,{enable_blanker:false,enable_notch:false,enable_bandpass:false}),O(4300,{finalBandLimit:false})]);
 const damaged=radio(3);for(let n=0;n<damaged.length;n++)if(n>48000&&n<72000)damaged[n]=0;
 compare('silence from the radio',3,start,damaged);
}
