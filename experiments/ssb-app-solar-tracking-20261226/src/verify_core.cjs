// Check split-front-end replay against the same worklet's integrated notch bank.
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
global.sampleRate=48000;global.AudioWorkletProcessor=class{constructor(){this.port={postMessage(){}};}};
global.registerProcessor=()=>{};
let s=fs.readFileSync(path.join(__dirname,'live_worklet.js'),'utf8'),e=s.lastIndexOf('}');
vm.runInThisContext(s.slice(0,e)+';globalThis.app={CommonFrontEndCore,ReceiverNotchBank};'+s.slice(e));
const a=new app.CommonFrontEndCore(),b=new app.CommonFrontEndCore(),bank=new app.ReceiverNotchBank(48000);
for(const p of [a,b])p.onMessage({type:'parameters',params:{blanker_mode:'v3',band_low:80,band_high:3000,notch:.95}});
let max=0,seed=1;
for(let n=0;n<300;n++){
 if(n%40===0){
  const v=[420,900,1500,2100].map(f=>({kind:'solar',freq:f+Math.floor(n/40)*2,width:8,depth:1}));
  a.onMessage({type:'notches',notches:v});bank.set(v);
 }
 const x=new Float32Array(128),ay=new Float32Array(128),by=new Float32Array(128),tap=new Float32Array(128),tmp=new Float32Array(128);
 for(let i=0;i<128;i++){seed=(1664525*seed+1013904223)>>>0;x[i]=.1*(seed/2**32-.5);}
 a.process([[x]],[[ay]]);b.process([[x]],[[by],[tap],[tmp]]);
 for(let i=0;i<128;i++)max=Math.max(max,Math.abs(ay[i]-bank.tick(tap[i],.95)));
}
console.log(JSON.stringify({samples:300*128,maxAbsoluteDifference:max}));
if(max>1e-5)process.exitCode=1;
