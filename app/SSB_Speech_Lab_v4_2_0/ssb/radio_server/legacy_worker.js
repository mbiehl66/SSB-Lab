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
let dsp, config;
function reset(){dsp=new Processor();dsp.port.onmessage({data:{type:'parameters',params:config.params}});dsp.port.onmessage({data:{type:'notches',notches:config.notches||[],solarComb:!!config.solarComb}});}
function handle(m){
 if(m.op==='init'){config=m.config;reset();return {ok:true};}
 if(!dsp)throw Error('Engine not initialized');
 if(m.op==='reset'){reset();return {ok:true};}
 if(m.op!=='audio')throw Error('Invalid operation');
 const b=Buffer.from(m.pcm,'base64');if(!b.length||b.length%4||b.length>4096)throw Error('Invalid PCM block');
 const x=new Float32Array(b.length/4),y=new Float32Array(x.length);
 for(let i=0;i<x.length;i++)x[i]=b.readFloatLE(4*i);
 // Match the original browser render quantum, including state updates.
 for(let i=0;i<x.length;i+=128){const n=Math.min(i+128,x.length);dsp.process([[x.subarray(i,n)]],[[y.subarray(i,n)]]);}
 const out=Buffer.alloc(y.length*4);for(let i=0;i<y.length;i++)out.writeFloatLE(y[i],i*4);
 return {ok:true,pcm:out.toString('base64')};
}
readline.createInterface({input:process.stdin,crlfDelay:Infinity}).on('line',line=>{
 try{process.stdout.write(JSON.stringify(handle(JSON.parse(line)))+'\n');}
 catch(e){process.stdout.write(JSON.stringify({ok:false,error:String(e)})+'\n');}
});
