'use strict';
class RawSnrSpectrum{
 constructor(){
  this.n=16384;this.hop=4800;this.buffer=new Float64Array(this.n);this.re=new Float64Array(this.n);this.im=new Float64Array(this.n);this.rev=new Uint16Array(this.n);this.window=new Float64Array(this.n);
  for(let i=0;i<this.n;i++){let x=i,r=0;for(let b=0;b<14;b++){r=(r<<1)|(x&1);x>>=1;}this.rev[i]=r;this.window[i]=.42-.5*Math.cos(2*Math.PI*i/this.n)+.08*Math.cos(4*Math.PI*i/this.n);}
 }
 push(samples){
  if(samples.length!==this.hop)throw Error('Invalid raw VAD packet');
  const n=this.n;this.buffer.copyWithin(0,this.hop);this.buffer.set(samples,n-this.hop);
  const re=this.re,im=this.im;im.fill(0);
  for(let i=0;i<n;i++)re[this.rev[i]]=this.buffer[i]*this.window[i];
  for(let len=2;len<=n;len*=2){
   const half=len/2;
   for(let k=0;k<half;k++){
    const a=-2*Math.PI*k/len,c=Math.cos(a),s=Math.sin(a);
    for(let i=k;i<n;i+=len){const j=i+half,tr=c*re[j]-s*im[j],ti=s*re[j]+c*im[j];re[j]=re[i]-tr;im[j]=im[i]-ti;re[i]+=tr;im[i]+=ti;}
   }
  }
  const db=new Float32Array(n/2);for(let i=0;i<db.length;i++)db[i]=20*Math.log10(Math.max(1e-30,Math.hypot(re[i],im[i])/n));return db;
 }
}
function rawReferenceEligible(p,base,age){return !Number.isFinite(base?.snr)&&p?.referenceKind==='vad'&&Number.isFinite(p.snr)&&Number.isFinite(age)&&age>=0&&age<=350;}
const SSBRawSnr={RawSnrSpectrum,rawReferenceEligible};
if(typeof module!=='undefined'&&module.exports)module.exports=SSBRawSnr;
if(typeof window!=='undefined')window.SSBRawSnr=SSBRawSnr;
