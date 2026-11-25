'use strict';
const fs=require('node:fs'),path=require('node:path');
function tests(Meter,init,initCtl,frame){
 let n=0;const ck=(v,m)=>{if(!v)throw Error(m);n++;};
 const m=new Meter(48000,2048,512,250,2950,1),re=new Float64Array(2048),im=new Float64Array(2048);
 const set=(signal)=>{re.fill(0);for(let k=m.lo;k<=m.hi;k++)re[k]=signal&&k<m.lo+Math.floor(m.K/2)?Math.sqrt(1+m.K/Math.floor(m.K/2)):1;};
 const step=(signal)=>{set(signal);m.begin(re,im);for(let k=m.lo;k<=m.hi;k++){m.scalar(k,.5);re[k]*=.5;}m.finish(re,im);};
 // Start speech exactly at the reference update boundary, so this
 // deterministic test checks the ideal equation without reference refresh.
 for(let i=0;i<611;i++)step(false);
 ck(m.hasRef&&m.result===null,"noise-only reference");
 for(let i=0;i<188;i++)step(true);
 const expected=10*Math.log10(2/1.15-1);
 ck(m.result!==null&&Math.abs(m.result-expected)<.1,"expected corrected SNR: "+m.result+" vs "+expected);
 for(const order of [['mask','spectral','multi'],['multi','mask','spectral'],['spectral']]){
  const params={enable_nr:true,chain_order:order,chain_enabled:{mask:true,spectral:true,multi:true},chain_strength:{mask:.25,spectral:.5,multi:.1},adaptive_wide_noise:false};
  const a={fs:48000,params},b={fs:48000,params};for(const c of [a,b]){init(c);initCtl(c);}
  b.cfSnrMeter=new Meter(48000,2048,512,250,2950,2);
  for(let f=0;f<420;f++){
   for(let i=0;i<a.H;i++){const t=f*a.H+i,x=.02*Math.sin(t*.137)+.01*Math.sin(t*.391);a.ring[t&a.mask]=x;b.ring[t&b.mask]=x;}
   a.samples+=a.H;b.samples+=b.H;frame.call(a);frame.call(b);
   if(a.outRing.some((v,i)=>v!==b.outRing[i]))throw Error('Audio changed '+order+' frame '+f);
   a.outRing.fill(0);b.outRing.fill(0);a.normRing.fill(0);b.normRing.fill(0);
  }ck(true,"audio unchanged "+order);
 }
 return n;
}
const dir=path.join(__dirname,'../ssb/suppression/cf');const cf=fs.readFileSync(path.join(dir,'conventional_suppression.js'),'utf8'),meter=fs.readFileSync(path.join(dir,'cf_gain_snr.js'),'utf8');console.log('CF SNR checks:',new Function(cf+'\n'+meter+'\nreturn ('+tests.toString()+')(CFGainSnr,initializeConventionalState,initializeConventionalControls,conventionalProcessFrame);')());
