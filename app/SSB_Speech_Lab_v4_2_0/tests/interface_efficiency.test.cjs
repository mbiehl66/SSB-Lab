/* Page fixes found in the interface audit: each test failed before the fix. */
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const html=fs.readFileSync(path.join(__dirname,'../ssb/interface/interface.html'),'utf8');
const between=(a,b)=>{const i=html.indexOf(a),j=html.indexOf(b,i+a.length);assert.ok(i>=0&&j>i,a);return html.slice(i,j);};
const tick=()=>new Promise(r=>setImmediate(r));

test('a restarted bridge leaves one command loop, so a command runs once',async()=>{
 const pending=[],applied=[];
 const c=vm.createContext({HOST_ID:'x',UI_BUILD:1,hostCmdSeq:0,hostLoop:true,hostLoopRun:0,remoteWatching:false,remoteListening:false,
  publishHostState(){},staleReload(){},hostBridgeLose(){},setTimeout,applyRemoteCommand:async cmd=>{applied.push(cmd);await tick();},
  fetch:url=>new Promise(done=>pending.push({url,done:body=>done({json:async()=>body})}))});
 vm.runInContext(between('async function hostCommandLoop(){','function hostBridgeStart(){'),c);
 c.hostCommandLoop();c.hostCommandLoop();
 assert.equal(pending.length,2);
 const answer={owner:true,seq:1,commands:['send'],watching:true,listening:false};
 pending.splice(0).forEach(p=>p.done(answer));
 for(let i=0;i<6;i++)await tick();
 assert.deepEqual(applied,['send']);assert.equal(pending.length,1);
 assert.match(pending[0].url,/watching=1&listening=0/);
 c.hostLoop=false;pending[0].done(answer);
});

test('network audio survives chunks that split a sample',async()=>{
 const samples=Int16Array.from({length:4096},(_,i)=>i*7-14000),bytes=new Uint8Array(samples.buffer),played=[];
 const cuts=[0,1,2,1025,1028,3333,5000,8191,8192],chunks=cuts.slice(1).map((end,i)=>bytes.slice(cuts[i],end));
 const gain={gain:{},connect(){}};
 class Ctx{currentTime=0;state='running';destination={};createGain(){return gain;}resume(){return Promise.resolve();}close(){}
  createBuffer(_,n){const d=new Float32Array(n);return {duration:n/48000,getChannelData:()=>d};}
  createBufferSource(){return {connect(){},start(){played.push(...this.buffer.getChannelData(0));}};}}
 const els={'remote-listen':{classList:{add(){},remove(){}}},'spectrum-kind':{}};
 const c=vm.createContext({window:{AudioContext:Ctx},$:id=>els[id],remoteOn:false,remoteCtx:null,remoteNext:0,remoteGain:null,remoteMuted:false,remoteAbort:null,
  AbortController,Uint8Array,Int16Array,console:{warn(){}},remotePage:()=>true,remotePlayLabel(){},setTimeout,
  fetch:async()=>({ok:true,headers:{get:()=>null},body:{getReader:()=>({read:async()=>{if(chunks.length)return {value:chunks.shift(),done:false};throw Error('closed');}})}})});
 vm.runInContext(between('function remoteStop(){','/* Host/remote bridge.'),c);
 await c.remoteStart();
 assert.deepEqual(played,Array.from(samples,x=>Math.fround(x/32768)));
 assert.equal(els['remote-listen'].textContent,'Stream unavailable');
});

test('a cancelled band drag keeps the last frequency instead of jumping to the band edge',()=>{
 const listeners={},sent=[];
 const c=vm.createContext({live:{rigBandView:{lo:14e6,hi:14.35e6},rigHz:14.1e6,rigDragging:false},appMode:'ssb',rigLastSend:0,Date,performance,
  $:()=>({getBoundingClientRect:()=>({left:100,width:350}),setPointerCapture(){}}),updateRigBar(hz){c.live.rigHz=hz;},
  api:async(_,__,b)=>{sent.push(b.hz);},window:{addEventListener:(n,f)=>{listeners[n]=f;},removeEventListener(n){delete listeners[n];}}});
 vm.runInContext(between('function rigStepHz()','let rigPollBusy=false;'),c);
 c.rigDragStart({preventDefault(){},pointerId:1,clientX:200});
 listeners.pointermove({clientX:300});listeners.pointercancel({type:'pointercancel',clientX:0});
 assert.equal(c.live.rigHz,14.2e6);assert.equal(sent.at(-1),14.2e6);assert.equal(c.live.rigDragging,false);
 sent.length=0;c.setRigFrequency(null);assert.deepEqual(sent,[]);
});

test('a radio answer from before the last tuning step is ignored',async()=>{
 const shown=[];let answer;
 const c=vm.createContext({live:{rigTunedAt:0},performance,updateRigBar:hz=>shown.push(hz),api:()=>new Promise(r=>{answer=r;}),
  $:()=>null,document:{},syncTunerButton(){},syncSwr(){},recordDpdfMain(){}});
 vm.runInContext(between('let rigPollBusy=false;','async function updateSpectrum(){'),c);
 let poll=c.pollRig();c.live.rigTunedAt=performance.now()+1;answer({hz:1});await poll;assert.deepEqual(shown,[]);
 c.live.rigTunedAt=0;poll=c.pollRig();answer({hz:2});await poll;assert.deepEqual(shown,[2]);
});

test('losing the pointer during a cutoff drag applies that cutoff, not an old centre',()=>{
 const handlers={},calls=[];
 const c=vm.createContext({$:()=>({dataset:{},style:{},addEventListener:(n,f)=>{handlers[n]=f;}}),spectrumTarget:0,bandDragging:true,
  spectrumDrag:{mode:'high'},spectrumPointerDown(){},spectrumPointerMove(){},spectrumPointerEnd(){},spectrumPointerCancel(){},
  flushBandCentre:()=>calls.push('centre'),flushBandEdge:()=>calls.push('edge')});
 vm.runInContext(between('function spectrumBandInit(){','function changeBand(el){'),c);
 c.spectrumBandInit();handlers.lostpointercapture();assert.deepEqual(calls,['edge']);
});

test('several control changes cause one repaint',()=>{
 let frames=[],draws=0;
 const c=vm.createContext({spectrumDrawFrame:0,requestAnimationFrame:f=>frames.push(f),drawSpectrum(){draws++;}});
 vm.runInContext(between('function queueSpectrumDraw(){','// An averaged spectrum'),c);
 c.queueSpectrumDraw();c.queueSpectrumDraw();c.queueSpectrumDraw();assert.equal(frames.length,1);
 frames.pop()();assert.equal(draws,1);c.queueSpectrumDraw();assert.equal(frames.length,1);
});
