// Execute the pinned SSB worklet classes and UI solar tracker at 48 kHz.
// Binary protocol: u32 input sample count, float32 samples. Output is
// u32 JSON byte count, JSON, u32 output count, then two float32 arrays.
const fs=require('node:fs'), vm=require('node:vm'), path=require('node:path');
global.sampleRate=48000;
global.AudioWorkletProcessor=class {constructor(){this.port={postMessage(){},onmessage:null};}};
global.registerProcessor=()=>{};
let source=fs.readFileSync(path.join(__dirname,'live_worklet.js'),'utf8');
const end=source.lastIndexOf('}');
source=source.slice(0,end)+';globalThis.app={CommonFrontEndCore,SsbLiveProcessor,RealFFT,ReceiverNotchBank};'+source.slice(end);
vm.runInThisContext(source,{filename:'live_worklet.js'});
const Solar=require('./solar_comb.js');
const FS=48000,N=32768,B=128,WIN=new Float64Array(N);
for(let i=0;i<N;i++)WIN[i]=.42-.5*Math.cos(2*Math.PI*i/N)+.08*Math.cos(4*Math.PI*i/N);
function read(n){
  const b=Buffer.allocUnsafe(n);let off=0;
  while(off<n){const k=fs.readSync(0,b,off,n-off,null);if(!k){if(!off)return null;throw Error('truncated input');}off+=k;}
  return b;
}
function write(b){let n=0;while(n<b.length)n+=fs.writeSync(1,b,n,b.length-n);}
function word(n){const b=Buffer.alloc(4);b.writeUInt32LE(n);return b;}
function block(n=B){return new Float32Array(n);}
function processor(){const p=new app.SsbLiveProcessor();p.onMessage({type:'parameters',params:{
  enable_blanker:false,enable_bandpass:false,enable_notch:false,enable_nr:true,
  chain_order:['spectral','multi','mask'],chain_enabled:{spectral:true,multi:false,mask:false},
  chain_strength:{spectral:0.14444444444444443,multi:0,mask:0},mvdr_candidate:false,enable_gate:false
}});return p;}
function render(input){
  const length=Math.ceil(input.length/B)*B,pre=block(length);
  const front=new app.CommonFrontEndCore(),a=block(),b=block(),c=block();
  front.onMessage({type:'parameters',params:{blanker_mode:'v3',band_low:80,band_high:3000,notch:.95}});
  for(let pos=0;pos<length;pos+=B){
    const x=input.subarray(pos,pos+B);
    front.process([[x]],[[a],[b],[c]]);
    pre.set(b,pos); // actual worklet tap after furnace, before solar
  }
  const tracker=new Solar(),bank=new app.ReceiverNotchBank(FS);
  const nrOff=processor(),nrOn=processor(),off=block(length),on=block(length);
  const re=new Float64Array(N),im=new Float64Array(N),smooth=new Float64Array(N/2),db=new Float32Array(N/2);
  let next=1,events=[],trace=[],lastMode='',peak=0,locked=0,scans=0;
  const wet=block(),y0=block(),y1=block();
  for(let pos=0;pos<length;pos+=B){
    if(pos>=Math.ceil(next*FS*.1/B)*B){
      for(let i=0;i<N;i++){const j=pos-N+i;re[i]=(j>=0?pre[j]:0)*WIN[i];im[i]=0;}
      app.RealFFT.transform(re,im);
      for(let k=0;k<N/2;k++){
        const mag=Math.hypot(re[k],im[k])/N;
        smooth[k]=.55*smooth[k]+.45*mag;
        db[k]=20*Math.log10(Math.max(smooth[k],1e-20));
      }
      const result=tracker.update(db,FS/N,80,3000,14);
      bank.set(result.notches.map(v=>({...v,kind:'solar'})));
      if(process.env.SOLAR_TRACE==='1')trace.push({time_s:pos/FS,mode:result.mode,
        spacing:result.spacing,offset:tracker.offset,notches:result.notches.map(v=>v.freq)});
      scans++;if(result.mode==='locked'||result.mode==='hold')locked++;
      peak=Math.max(peak,result.notches.length);
      if(result.mode!==lastMode){events.push([+(pos/FS).toFixed(3),result.mode,result.notches.length]);lastMode=result.mode;}
      next++;
    }
    const x=pre.subarray(pos,pos+B);
    for(let i=0;i<B;i++)wet[i]=bank.tick(x[i],.95);
    nrOff.process([[x]],[[y0]]);
    nrOn.process([[wet]],[[y1]]);
    off.set(y0,pos);on.set(y1,pos);
  }
  return {off,on,meta:{scans,locked,peak,events,tracker:tracker.events,...(trace.length?{trace}:{})}};
}
for(;;){
  const h=read(4);if(!h)break;
  const n=h.readUInt32LE(0),buf=read(n*4);
  const x=new Float32Array(buf.buffer,buf.byteOffset,n);
  const {off,on,meta}=render(x),j=Buffer.from(JSON.stringify(meta));
  write(word(j.length));write(j);write(word(off.length));
  write(Buffer.from(off.buffer));write(Buffer.from(on.buffer));
}
