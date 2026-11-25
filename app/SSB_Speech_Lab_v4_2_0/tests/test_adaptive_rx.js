'use strict';
function policyTests(api){
  const {selectProfile,AdaptivePolicy,InputNoiseEstimator,impulseEvidence,FurnaceAcquisition}=api;
  let n=0;
  const check=(v,m)=>{if(!v)throw Error(m);n++;};
  for(const engine of ["conventional","dpdfnet"])for(const noise of ["unknown","diffuse","solar","furnace","mixed"])for(const band of ["unknown","weak","mid","strong","veryStrong"]){
    const p=selectProfile(engine,noise,band);
    check(p.engine===engine,"engine switched");
    check(!p.gate&&p.vad.mode==="cnn_gru","speech gate or VAD policy");
    check(engine!=="dpdfnet"||(!p.furnace&&Object.values(p.cf).every(x=>x===0)),"DPDF furnace/CF conflict");
    check(Object.values(p.cf).every(x=>x>=0&&x<=1)&&p.wet>=0&&p.wet<=1,"invalid strength");
  }
  let p=new AdaptivePolicy();p.furnace=true;
  check(p.update("conventional",{snr:-10,diffuse:false},0).band==="unknown","no immediate jump");
  check(p.update("conventional",{snr:-10,diffuse:false},1999).band==="unknown","dwell");
  check(p.update("conventional",{snr:-10,diffuse:false},2000).cf.spectral===.70,"weak furnace");
  check(!p.update("dpdfnet",{snr:-10,diffuse:false},2001).furnace,"manual DPDF switch");
  p.observeImpulse(true,2100);p.observeImpulse(true,2200);
  check(p.update("conventional",{snr:-10},2300).impulse,"impulse hold");
  check(!p.update("conventional",{snr:-10},4300).impulse,"impulse expiry");
  p.reset();check(!p.furnace&&!p.solar&&p.band==="unknown","reset");
  const est=new InputNoiseEstimator(),db=new Float32Array(1024).fill(-60);
  for(let i=0;i<70;i++)est.observe(db,5,250,2950,i*100);
  check(est.current.snr===null&&est.current.diffuse,"stationary diffuse noise: no false speech SNR");
  for(let i=70;i<95;i++)est.observe(new Float32Array(1024).fill(-54),5,250,2950,i*100);
  check(est.current.snr>3&&est.current.snr<6,"known excess");
  check(!impulseEvidence(new Float32Array(1024).fill(.03)),"steady control");
  const x=new Float32Array(1024).fill(.001);x[12]=.5;check(impulseEvidence(x),"isolated pulse");
  const fake={reset(){},update(){return {notches:[]}}};
  const f=new FurnaceAcquisition(fake);
  check(!f.update(new Float32Array(512).fill(-60),10,800,2950).active,"unsupported geometry");
  for(let i=0;i<100;i++)check(!f.update(new Float32Array(512).fill(-60),48000/4096,800,2950).active,"stationary false lock");
  return n;
}
const api=require('../ssb/interface/adaptive_rx.js');
console.log('Adaptive policy checks passed:',policyTests(api));
