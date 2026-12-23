const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const app=path.resolve(__dirname,'../../app/SSB_Speech_Lab_v4_2_0');
const Tracker=require(path.join(app,'ssb/interference/solar_comb.js'));
const procs={};
const c=vm.createContext({sampleRate:48000,AudioWorkletProcessor:class{constructor(){this.port={postMessage(){}}}},registerProcessor:(n,p)=>procs[n]=p});
vm.runInContext(fs.readFileSync(path.join(app,'worklets/front_end_worklet.js'),'utf8'),c);
const front=new procs['ssb-front-end']();
front.onMessage({type:'parameters',params:{enable_bandpass:false,enable_blanker:false,enable_notch:true,notch:.95}});
const Floats=p=>{const b=fs.readFileSync(p);return new Float32Array(b.buffer,b.byteOffset,b.length/4)};
let input=Floats(process.argv[2]), spectra=Floats(process.argv[3]), result=new Float32Array(input.length);
let tracker=new Tracker(), max=0, seen=0;
for(let i=0;i<input.length;i+=128){
 if(i%4800<128 && Math.floor(i/4800)>0){
  const j=Math.floor(i/4800)-1;
  if(j*16384+16384<=spectra.length){
   const r=tracker.update(spectra.subarray(j*16384,(j+1)*16384),48000/32768,80,3000,14);
   // Match current UI depth-priority merge.
   const ns=[];for(const n of r.notches.slice().sort((a,b)=>b.depth-a.depth)){if(ns.every(x=>Math.abs(x.freq-n.freq)>Math.max(6,Math.min(20,Math.min(x.width||8,n.width||8)*.6))))ns.push(n);if(ns.length>=48)break;}
   front.onMessage({type:'notches',notches:ns,solarComb:true});max=Math.max(max,ns.length);if(r.mode==='locked')seen++;
  }
 }
 const n=Math.min(128,input.length-i),out=result.subarray(i,i+n);
 front.process([[input.subarray(i,i+n)]],[[out]]);
}
fs.writeFileSync(process.argv[4],Buffer.from(result.buffer));console.log(JSON.stringify({max_notches:max,locked_scans:seen}));
