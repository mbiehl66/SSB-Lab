'use strict';
const fs=require('fs'),path=require('path');
const [app,inp,prefix,condition]=process.argv.slice(2);
const source=p=>fs.readFileSync(path.join(app,p),'utf8');
let registry={};
class Worklet {constructor(){this.port={onmessage:null,postMessage:()=>{}};}}
function load(src){new Function('sampleRate','AudioWorkletProcessor','registerProcessor',src)(48000,Worklet,(n,c)=>registry[n]=c);}
load(source('worklets/front_end_worklet.js'));
const New=registry['ssb-front-end'];
load(fs.readFileSync(path.join(__dirname,'legacy_front.js'),'utf8'));
const Old=registry['ssb-front-end'];
const liveSrc=source('worklets/live_worklet.js');
load(liveSrc);
const fftSrc=liveSrc.slice(liveSrc.indexOf('class RealFFT {'),liveSrc.indexOf('// Three-frame regularized MVDR'));
const FFT=new Function(fftSrc+';return RealFFT;')();
const Live=registry['ssb-live-dsp'];
const Furnace=require(path.join(app,'ssb/interference/furnace_comb.js'));
const Solar=require(path.join(app,'ssb/interference/solar_comb.js'));
const ft=new Furnace(),st=new Solar(),stSeparate=new Solar();
const separate=new New(),shared=new Old();
function send(o,m){o.port.onmessage({data:m});}
const fp={enable_blanker:false,enable_bandpass:true,enable_notch:true,band_low:250,band_high:2950,band_order:4,notch:.95,furnace_detector:condition!=='solar'};
send(separate,{type:'parameters',params:fp});send(shared,{type:'parameters',params:fp});
let fn=[],sn=[],ss=[],pending=null;
separate.port.postMessage=m=>{if(m.type==='furnaceSpectrum')pending=m;};
const nr=[new Live(),new Live()];
const alpha=[.95,.93214,.91429,.9,.9,.9,.85,.725,.6,.50714,.43571,.36429,.30714,.25357,.2];
const pos=7*14/9,lo=Math.floor(pos),a=alpha[lo]*(1-(pos-lo))+alpha[lo+1]*(pos-lo);
const strength=.8*((1-a)/.8)+.2*7/9;
for(const o of nr)send(o,{type:'parameters',params:{enable_blanker:false,enable_bandpass:false,enable_notch:false,enable_nr:true,fast_path:false,low_latency:false,chain_order:['spectral'],chain_enabled:{spectral:true,mask:false,multi:false},chain_strength:{spectral:strength,mask:0,multi:0},mvdr_candidate:true,mvdr_level:8,enable_gate:false,level_match:false}});
function update(){
 let list=[...ss.map(n=>({...n,kind:'solar'})),...fn.map(n=>({...n,kind:'furnace'}))];
 list.sort((a,b)=>(b.depth||0)-(a.depth||0));
 const merged=[],legacy=[];
 for(const n of list){
  const close=(x)=>Math.abs(x.freq-n.freq)<=Math.max(6,Math.min(20,Math.min(x.width||8,n.width||8)*.6));
  if(merged.every(x=>x.kind!==n.kind||!close(x)))merged.push(n);
 }
 const oldList=[...sn.map(n=>({...n,kind:'solar'})),...fn.map(n=>({...n,kind:'furnace'}))].sort((a,b)=>(b.depth||0)-(a.depth||0));
 for(const n of oldList){const close=x=>Math.abs(x.freq-n.freq)<=Math.max(6,Math.min(20,Math.min(x.width||8,n.width||8)*.6));
  if(legacy.length<60&&legacy.every(x=>!close(x)))legacy.push(n);
 }
 send(separate,{type:'notches',notches:merged});
 send(shared,{type:'notches',notches:legacy,solarComb:true});
}
// Web Audio analyser uses a periodic Blackman window and magnitude smoothing.
// Raw input is zero padded before t=0. Scan timing follows the app's 100 ms UI timer.
const N=32768,re=new Float64Array(N),im=new Float64Array(N),win=new Float64Array(N),mags=[new Float64Array(N/2),new Float64Array(N/2)],db=new Float32Array(N/2);
for(let i=0;i<N;i++)win[i]=.42-.5*Math.cos(2*Math.PI*i/N)+.08*Math.cos(4*Math.PI*i/N);
function solarScan(x,end,which){
 const mag=mags[which];
 re.fill(0);im.fill(0);
 for(let i=0;i<N;i++){const j=end-N+i;re[i]=(j>=0&&j<x.length?x[j]:0)*win[i];}
 FFT.transform(re,im);
 for(let i=0;i<N/2;i++){mag[i]=.55*mag[i]+.45*Math.hypot(re[i],im[i])/N;db[i]=20*Math.log10(mag[i]+1e-12);}
 return (which===0?st:stSeparate).update(db,48000/N,250,2950,14).notches;
}
const b=fs.readFileSync(inp),x=new Float32Array(b.buffer,b.byteOffset,b.byteLength/4);
const length=Math.ceil((x.length+4096)/128)*128;
const residual=new Float32Array(length),stage2=new Float32Array(128);
const out=[new Float32Array(length),new Float32Array(length)];
const block=new Float32Array(128),f=[new Float32Array(128),new Float32Array(128)],y=[new Float32Array(128),new Float32Array(128)],ref=new Float32Array(128);
let next=4800,scans=0,fsct=0;
for(let t=0;t<length;t+=128){
 if(pending){fn=ft.update(pending.db,pending.hz,800,2950).notches;pending=null;fsct++;update();}
 if(condition!=='furnace'&&t>=next){sn=solarScan(x,t,0);ss=solarScan(residual,t,1);next+=4800;scans++;update();}
 block.fill(0);block.set(x.subarray(t,Math.min(t+128,x.length)));
 separate.process([[block]],[[f[0]],[stage2]]);residual.set(stage2,t);shared.process([[block]],[[f[1]]]);
 for(let k=0;k<2;k++){
  nr[k].process([[f[k]]],[[y[k]],[ref]]);out[k].set(y[k],t);
 }
}
for(let k=0;k<2;k++){
 const aligned=out[k].subarray(2047,2047+x.length);
 fs.writeFileSync(prefix+(k===0?'.separate.f32':'.shared.f32'),Buffer.from(aligned.buffer,aligned.byteOffset,aligned.byteLength));
}
process.stdout.write(JSON.stringify({solar_scans:scans,furnace_scans:fsct})+'\n');
