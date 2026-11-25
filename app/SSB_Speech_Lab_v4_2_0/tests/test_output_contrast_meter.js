'use strict';
function test(Meter,Output){
 let n=0;const ck=(v,m)=>{if(!v)throw Error(m);n++;};
 const a=new Float32Array(1024).fill(-60),b=a.slice(),hz=3,lo=250,hi=2950,k0=Math.ceil(lo/hz),k1=Math.floor(hi/hz),bins=k1-k0+1,half=Math.floor(bins/2);
 for(let k=k0;k<k0+half;k++)b[k]+=10*Math.log10(1+bins/half);
 const o=new Output(Meter);
 for(const key of ['off|off','off|classic','off|v3','cf|off','cf|classic','dpdf|off','dpdf|v3']){
  o.reset();
  let r;
  for(let i=0;i<60;i++)r=o.observe(a,hz,lo,hi,i*100,key,500);
  ck(r.snr===null,'noise only not signal '+key);
  ck(Math.abs(r.backgroundDb-10*Math.log10(2*bins*1e-6/.3046))<.01,'background scale '+key);
  for(let i=60;i<90;i++)r=o.observe(b,hz,lo,hi,i*100,key,500);
  ck(r.snr!==null&&Math.abs(r.snr)<.01,'0 dB shaped contrast '+key);
  r=o.observe(b,hz,lo,hi,9000,key+'changed',500);
  ck(r.snr===null&&r.backgroundDb===null,'no stale reading after setting switch');
 }
 o.reset();for(let i=0;i<60;i++)o.observe(a,hz,lo,hi,i*100,'same',0);
 const high=new Float32Array(1024).fill(-48);
 let r;for(let i=60;i<120;i++)r=o.observe(high,hz,lo,hi,i*100,'same',0);
 ck(r.snr===null,'uniform gain step not speech after settling');
 r=o.observe(a,hz,lo,hi,13000,'same',0);ck(r.snr===null&&r.backgroundDb===null,'clock gap');
 r=o.observe(null,hz,lo,hi,13100,'same');ck(r.snr===null&&r.backgroundDb===null,'no output');
 return n;
}
const Meter=require('../ssb/interface/snr_meter.js');const Output=require('../ssb/interface/output_contrast_meter.js');console.log('Output contrast checks:',test(Meter,Output));
