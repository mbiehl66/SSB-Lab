'use strict';
const fs=require('node:fs'),path=require('node:path');
function tests(Meter,Original,Output,CF){
 let n=0;const check=(x,m)=>{if(!x)throw Error(m);n++;};
 const base=new Float32Array(1024).fill(-60),mixed=base.slice(),hi=2950,lo=250,hz=3,k0=Math.ceil(lo/hz),k1=Math.floor(hi/hz),K=k1-k0+1,half=Math.floor(K/2);
 for(let k=k0;k<k0+half;k++)mixed[k]+=10*Math.log10(1+K/half);
 const old=new Original(),slow=new Meter(),fast=new Meter(500),out=new Output(Meter);
 for(let i=0;i<160;i++){
  const db=i<80?base:i<120?mixed:base;
  const a=old.observe(db,hz,lo,hi,i*100),b=slow.observe(db,hz,lo,hi,i*100),c=fast.observe(db,hz,lo,hi,i*100);
  check(JSON.stringify(a)===JSON.stringify(b)&&a.snr===c.snr&&a.state===c.state,"controller invariant "+i);
  if(i===80)check(Math.abs(c.displaySnr-10*Math.log10(1-Math.exp(-100/500)))<.01,"input linear power step");
 }
 const p=new Meter(250),o=new Original();
 for(let i=0;i<240;i++){
  const db=i<160?base:mixed,r=p.observe(db,hz,lo,hi,i*50);
  if(i%2===0){const q=o.observe(db,hz,lo,hi,i*50);check(r.snr===q.snr&&r.state===q.state,"decimated reference "+i);}
  if(i===160)check(Math.abs(r.displaySnr-10*Math.log10(1-Math.exp(-.05/.25)))<.01,"250ms output step");
 }
 check(p.observe(base,hz,lo,hi,20000).displaySnr===null,"gap resets");
 let r;for(let i=0;i<160;i++)r=out.observe(base,hz,lo,hi,i*50,'a',0);
 check(r.snr===null&&Number.isFinite(r.backgroundDb),"speaker noise reference");
 r=out.observe(mixed,hz,lo,hi,8000,'a',0);check(Math.abs(r.snr-10*Math.log10(1-Math.exp(-.05/.25)))<.01,"output fast value");
 r=out.observe(mixed,hz,lo,hi,8050,'b',500);check(r.snr===null&&r.backgroundDb===null,"config reset");
 const c=new CF(48000,2048,512,250,2950,1),re=new Float64Array(2048),im=new Float64Array(2048);
 const tick=s=>{re.fill(0);for(let k=c.lo;k<=c.hi;k++)re[k]=s&&k<c.lo+Math.floor(c.K/2)?Math.sqrt(1+c.K/Math.floor(c.K/2)):1;c.begin(re,im);for(let k=c.lo;k<=c.hi;k++){c.scalar(k,.5);re[k]*=.5;}c.finish(re,im);};
 for(let i=0;i<611;i++)tick(false);check(c.hasRef&&c.ewValid>.95&&c.result===null,"CF noise only");
 for(let i=0;i<188;i++)tick(true);check(Math.abs(c.result-10*Math.log10(2/1.15-1))<.1,"CF steady");
 check(Math.abs(c.alpha-(1-Math.exp(-512/(48000*.25))))<1e-12,"CF tau");
 return n;
}
const Meter=require('../ssb/interface/snr_meter.js'),Output=require('../ssb/interface/output_contrast_meter.js');const cf=fs.readFileSync(path.join(__dirname,'../ssb/suppression/cf/cf_gain_snr.js'),'utf8');const CF=new Function(cf+';return CFGainSnr;')();
console.log('Display timing checks:',tests(Meter,Meter,Output,CF));
