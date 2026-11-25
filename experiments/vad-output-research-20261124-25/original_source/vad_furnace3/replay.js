const fs=require('fs');const Solar=require('./solar_comb');const Furnace=require('./furnace_comb');
let [input,spectra,output,diag,kind,hopS,nfftS,binsS,strengthS]=process.argv.slice(2);let hop=+hopS,nfft=+nfftS,bins=+binsS,strength=+strengthS;let fsHz=48000;
function read(p){let b=fs.readFileSync(p);return new Float32Array(b.buffer,b.byteOffset,b.byteLength/4)}
let x=read(input),spec=read(spectra),y=new Float32Array(x.length);let tracker=kind==='solar'?new Solar():new Furnace();let notches=[],events=[];let a=1-Math.exp(-1/(fsHz*.03));
class Notch{constructor(){this.z1=0;this.z2=0;this.freq=0;this.width=0;this.mixDepth=0;}set(freq,width){if(Math.abs(freq-this.freq)<.15&&width===this.width)return;this.freq=freq;this.width=width;let w=2*Math.PI*freq/fsHz,Q=freq/width,al=Math.sin(w)/(2*Q),d=1+al;this.b0=1/d;this.b1=-2*Math.cos(w)/d;this.b2=1/d;this.a1=this.b1;this.a2=(1-al)/d;}tick(x){let y=this.b0*x+this.z1;this.z1=this.b1*x-this.a1*y+this.z2;this.z2=this.b2*x-this.a2*y;return y;}}
for(let pos=0,i=0;pos<x.length;pos+=hop,i++){
 if(i>0){let db=spec.subarray((i-1)*bins,i*bins);let r=tracker.update(db,fsHz/nfft,kind==='solar'?250:800,2950,14);let old=notches,claimed=new Set();notches=r.notches.slice(0,48).map(v=>{let n=old.find(x=>!claimed.has(x)&&Math.abs(x.freq-v.freq)<Math.max(16,Math.min(x.width||v.width,v.width)*.25));if(n)claimed.add(n);else n=new Notch();n.set(v.freq,v.width);n.depth=v.depth;return n;});for(let n of old)if(!claimed.has(n)&&n.mixDepth>.002&&notches.length<60){n.depth=0;notches.push(n);}events.push({t:pos/fsHz,mode:r.mode,lines:r.notches.length,spacing:r.spacing??null});}
 for(let j=pos;j<Math.min(x.length,pos+hop);j++){let v=x[j];for(let n of notches){n.mixDepth+=(n.depth-n.mixDepth)*a;v+=(n.tick(v)-v)*strength*n.mixDepth;}y[j]=v;}
}
fs.writeFileSync(output,Buffer.from(y.buffer));fs.writeFileSync(diag,JSON.stringify(events));
