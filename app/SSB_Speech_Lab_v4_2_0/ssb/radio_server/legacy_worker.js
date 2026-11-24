/* Execute the existing generated DSP bundle without a browser. JSON-lines IPC. */
'use strict';
const readline=require('node:readline');
const path=require('node:path');
const kind=process.argv[2];
if(!['front','conventional'].includes(kind))throw Error('Invalid engine');
let Processor;
global.sampleRate=48000;
global.AudioWorkletProcessor=class {constructor(){this.port={postMessage(){},onmessage:null};}};
global.registerProcessor=(name,cls)=>{Processor=cls;};
require(path.resolve(__dirname,'../../worklets',kind==='front'?'front_end_worklet.js':'live_worklet.js'));
let dsp, config, tracker, trackerResult, signalMode;
const TrackingBank=require('./tracking_bank.js');
function reset(){dsp=new Processor();dsp.port.onmessage({data:{type:'parameters',params:config.params}});dsp.port.onmessage({data:{type:'notches',notches:config.notches||[],solarComb:!!config.solarComb}});
 tracker=new TrackingBank(config);trackerResult=null;signalMode=config.signal_mode||'ssb';}
function applyTrackedNotches(result){
 trackerResult=result;
 const list=result?.notches||[];
 dsp.port.onmessage({data:{type:'notches',notches:config.auto_notch?list.slice(0,1):list,solarComb:!!(config.solar||config.furnace)}});
 // Front-end worklet can retain fading old notches. Keep only one physical
 // automatic notch, even during a handover. A lone retiring notch may fade.
 if(config.auto_notch)dsp.notches=dsp.notches.slice(0,1);
}
function scan(kind,db){
 applyTrackedNotches(tracker.scan(kind,db));
}
function handle(m){
 if(m.op==='init'){config=m.config;reset();return {ok:true};}
 if(!dsp)throw Error('Engine not initialized');
 if(m.op==='reset'){reset();return {ok:true};}
 if(m.op!=='audio')throw Error('Invalid operation');
 const b=Buffer.from(m.pcm,'base64');if(!b.length||b.length%4||b.length>4096)throw Error('Invalid PCM block');
 const x=new Float32Array(b.length/4),y=new Float32Array(x.length);
 for(let i=0;i<x.length;i++)x[i]=b.readFloatLE(4*i);
 // Match the original browser render quantum, including state updates.
 const nextMode=m.signal_mode||signalMode;
 if(!['ssb','digital'].includes(nextMode))throw Error('Invalid signal mode');
 if(nextMode!==signalMode){
  signalMode=nextMode;tracker=new TrackingBank(config);trackerResult=null;
  if(config.auto_notch||config.solar||config.furnace)dsp.notches=[];
 }
 if(signalMode==='ssb'&&Object.prototype.hasOwnProperty.call(m,'tracker_update'))applyTrackedNotches(m.tracker_update);
 const scans=signalMode==='ssb'?(m.scans||[]):[];let offset=0;
 function render(end){while(offset<end){const n=Math.min(offset+128,end);dsp.process([[x.subarray(offset,n)]],[[y.subarray(offset,n)]]);offset=n;}}
 for(const [at,kind,db] of scans){if(!Number.isInteger(at)||at<offset||at<=0||at>x.length)throw Error('Invalid spectrum offset');render(at);scan(kind,db);}
 render(x.length);
 const out=Buffer.alloc(y.length*4);for(let i=0;i<y.length;i++)out.writeFloatLE(y[i],i*4);
 return {ok:true,pcm:out.toString('base64'),tracker:trackerResult,active_notches:dsp.notches.length};
}
readline.createInterface({input:process.stdin,crlfDelay:Infinity}).on('line',line=>{
 try{process.stdout.write(JSON.stringify(handle(JSON.parse(line)))+'\n');}
 catch(e){process.stdout.write(JSON.stringify({ok:false,error:String(e)})+'\n');}
});
