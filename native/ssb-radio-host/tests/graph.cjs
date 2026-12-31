// The whole sound path of the page: the Rust program must give the sound, the
// display taps and the messages of the application's own dsp_worker.js.
// Needs the program: cargo build --release. Run with: node --test tests/graph.cjs
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),vm=require('node:vm'),{execFileSync}=require('node:child_process');
const crate=path.join(__dirname,'..'),app=path.join(crate,'../../app/SSB_Speech_Lab_v4_2_0');
const program=path.join(crate,'target/release/ssb-radio-host'+(process.platform==='win32'?'.exe':''));
const STEP=1024,clone=v=>JSON.parse(JSON.stringify(v));
function worker(input,events){
 const audio=[],messages=[];let step=0;
 const context={performance,console,postMessage:m=>{if(m.audio)audio.push(Float32Array.from(m.audio));else if(!m.loaded)messages.push({step,m:m.data?.db?{id:m.id,data:{type:m.data.type,db:Array.from(m.data.db)}}:clone(m)});}};
 context.self=context;vm.createContext(context);
 context.importScripts=url=>vm.runInContext(fs.readFileSync(path.join(app,'worklets',url),'utf8'),context);
 vm.runInContext(fs.readFileSync(path.join(app,'ssb/audio/dsp_worker.js'),'utf8'),context);
 const send=data=>context.onmessage({data});
 for(const f of ['live','front_end','output','if_demod'])send({op:'load',url:f+'_worklet.js'});
 let next=0;const source=events.find(e=>e.name==='pcm-source').id;
 for(;(step+1)*STEP<=input.length;step++){
  while(next<events.length&&events[next].at<=step)send(clone(events[next++]));
  send({op:'message',id:source,data:{type:'pcm',buffer:input.slice(step*STEP,(step+1)*STEP).buffer}});
 }
 return {audio,messages};
}
function rust(input,events){
 const folder=fs.mkdtempSync(path.join(os.tmpdir(),'ssb-graph-')),file=n=>path.join(folder,n);
 try{
  fs.writeFileSync(file('in'),Buffer.from(input.buffer));fs.writeFileSync(file('events'),JSON.stringify(events));
  const text=execFileSync(program,['render-graph',file('in'),file('events'),file('out')],{encoding:'utf8',maxBuffer:1e9}),bytes=fs.readFileSync(file('out'));
  return {audio:new Float32Array(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.length)),messages:text.trim().split('\n').map(l=>JSON.parse(l))};
 }finally{fs.rmSync(folder,{recursive:true});}
}
let seed=3;const random=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/2147483648-1;};
const voice=t=>.12*Math.sin(2*Math.PI*650*t)*(Math.sin(2*Math.PI*1.3*t)>0?1:0)+.05*Math.sin(2*Math.PI*1700*t);
// Ordinary receiver sound with mains harmonics, or the 12 kHz IF with a voice on one sideband.
const sound=(seconds,shape)=>Float32Array.from({length:Math.floor(48000*seconds/STEP)*STEP},(_,n)=>shape(n/48000)+.004*random());
const af=t=>voice(t)+[2,3,4,5,6,7,8].reduce((s,k)=>s+.01*Math.sin(2*Math.PI*120*k*t),0);
const ifSound=t=>.1*Math.cos(2*Math.PI*12650*t)*(Math.sin(2*Math.PI*1.3*t)>0?1:0)+.05*Math.cos(2*Math.PI*13700*t)+.03*Math.cos(2*Math.PI*11000*t);
// The nodes, connections and taps of livePrepareAudio and usbStart in the page.
const CF=1,OUT=2,FRONT=3,SOURCE=4,IF=5;
const params={enable_blanker:true,blanker_mode:'v3',blank_threshold:11,blank_max_ms:2,enable_bandpass:true,band_low:80,band_high:3000,band_order:4,enable_notch:true,notch:.95,notch_width:8,enable_nr:true,chain_order:['spectral'],chain_enabled:{spectral:true},chain_strength:{spectral:.14444},enable_gate:false,mvdr_candidate:false,adaptive_wide_noise:false};
const message=(at,id,data)=>({at,op:'message',id,data});
const start=(furnace=false)=>[
 {op:'create',id:CF,name:'ssb-live-dsp',channels:[2]},{op:'create',id:OUT,name:'ssb-output-rms',channels:[1,1]},{op:'create',id:FRONT,name:'ssb-front-end',channels:[1,1,1]},
 {op:'tap',from:OUT,output:0,slot:0,channels:1},{op:'tap',from:OUT,output:1,slot:1,channels:1},
 {op:'create',id:SOURCE,name:'pcm-source',channels:[1]},{op:'create',id:IF,name:'ssb-if-auto',channels:[1]},
 {op:'tap',from:SOURCE,output:0,slot:2,channels:1},{op:'link',from:SOURCE,output:0,to:IF},{op:'link',from:IF,output:0,to:FRONT},{op:'link',from:FRONT,output:0,to:CF},{op:'link',from:CF,output:0,to:OUT},
 {op:'tap',from:FRONT,output:0,slot:3,channels:1},{op:'tap',from:FRONT,output:1,slot:4,channels:1},{op:'tap',from:FRONT,output:2,slot:5,channels:1},{op:'tap',from:IF,output:0,slot:6,channels:1},
 message(0,FRONT,{type:'parameters',params:{...params,furnace_detector:furnace}}),
 message(0,CF,{type:'parameters',params:{...params,enable_blanker:false,enable_bandpass:false,enable_notch:false,low_latency:false,fast_path:false},bypass:false}),message(0,CF,{type:'mix',wet:.95}),message(0,CF,{type:'resetBlanker'}),message(0,FRONT,{type:'resetBlanker'}),message(0,OUT,{type:'settings',vadEnabled:false,vadGainGuard:false,gateVadEnabled:false,qsoSession:null}),message(0,CF,{type:'vad_guidance',enabled:false,agreement:0}),
 message(0,OUT,{type:'settings',fixedOutput:true,gateEnabled:true,gateThreshold:-35,gateDepth:6,gateHold:150,gateRelease:230,match:false,gain:2,bypass:false,lufsTarget:false,finalBandLimit:true,finalBandLow:80,finalBandHigh:3000,finalBandOrder:4}),
].map(e=>({at:0,...e}));
function close(a,b,where){
 if(typeof a==='number'&&typeof b==='number')return assert.ok(Math.abs(a-b)<2e-4,`${where}: ${a} and ${b}`);
 if(a&&typeof a==='object')for(const k in a){if(b?.[k]===undefined)continue;close(a[k],b[k],where+'.'+k);}
 else assert.equal(b,a,where);
}
function compare(name,input,events,check){
 test(name,t=>{
  const a=worker(input,events),b=rust(input,events);let worst=0,at=0,equal=0;const loud=[];
  for(const block of a.audio)for(let i=0;i<block.length;i++,at++){const d=Math.abs(block[i]-b.audio[at]);assert.ok(d<=5e-7,`sample ${at}, slot ${Math.floor(i/STEP)}: ${block[i]} and ${b.audio[at]}`);worst=Math.max(worst,d);equal+=d===0;const slot=Math.floor(i/STEP);loud[slot]=Math.max(loud[slot]||0,Math.abs(block[i]));}
  assert.equal(at,b.audio.length);assert.ok(loud.every(v=>v>.02),'every output has a signal: '+loud);
  assert.equal(b.messages.length,a.messages.length,'number of messages');
  a.messages.forEach((m,i)=>{assert.equal(b.messages[i].step,m.step);close(m.m,b.messages[i].m,`message ${i} (${m.m.data?.type})`);});
  check?.(b.messages.map(m=>m.m.data));t.diagnostic(`largest difference ${worst.toExponential(2)}, ${(100*equal/at).toFixed(3)}% of samples identical, ${a.messages.length} messages`);
 });
}
const notches=(at,shift)=>message(at,FRONT,{type:'notches',notches:[...[2,3,4,5].map(k=>({freq:120*k+shift,width:6,depth:.9,kind:'furnace'})),{freq:700+shift,width:10,depth:1,kind:'solar'},{freq:1700,width:20,kind:'tone'}]});
compare('receiver sound, furnace detector and notches',sound(6,af),[...start(true),notches(60,0),notches(120,.7)],m=>assert.ok(m.some(d=>d.type==='furnaceSpectrum')));
compare('12 kHz IF, both sidebands and a moved carrier',sound(6,ifSound),[...start(),message(90,IF,{type:'sideband',side:'lsb'}),message(130,IF,{type:'carrier',hz:11950}),message(180,IF,{type:'sideband',side:'usb'})],m=>assert.ok(m.some(d=>d.type==='input-mode'&&d.mode==='if')));
compare('a change from receiver sound to IF and forced modes',sound(9,t=>t<2.5?af(t):t<6?ifSound(t):af(t)),[...start(),message(320,IF,{type:'mode',mode:'if'}),message(350,IF,{type:'mode',mode:'af'}),message(380,IF,{type:'mode',mode:'auto'})]);
test('the page is told when a processor or setting is not available',()=>{
 const b=rust(sound(.1,af),[...start(),{at:1,op:'create',id:9,name:'ssb-neural-monitor',channels:[2]},message(2,OUT,{type:'settings',fixedOutput:false})]);
 assert.deepEqual(b.messages.filter(m=>m.m.error).map(m=>m.m.id),[9,OUT]);
});
