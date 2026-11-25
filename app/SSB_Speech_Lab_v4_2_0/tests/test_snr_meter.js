'use strict';
function meterTests(Meter){
 let checks=0;const check=(x,m)=>{if(!x)throw Error(m);checks++;};
 const meter=new Meter(),bins=1024,hz=3,lo=250,hi=2950,stationary=new Float32Array(bins).fill(-60);
 for(let i=0;i<100;i++)meter.observe(stationary,hz,lo,hi,i*100);
 check(meter.current.snr===null&&meter.ref!==null,"noise only");
 const mixed=stationary.slice(),k0=Math.ceil(lo/hz),k1=Math.floor(hi/hz),n=k1-k0+1,half=Math.floor(n/2),gain=10*Math.log10(1+n/half);
 for(let k=k0;k<k0+half;k++)mixed[k]+=gain;
 for(let i=100;i<140;i++)meter.observe(mixed,hz,lo,hi,i*100);
 check(Math.abs(meter.current.snr)<.01&&meter.current.snr!==null,"0 dB shaped excess: "+JSON.stringify(meter.current));
 meter.reset();for(let i=0;i<100;i++)meter.observe(stationary,hz,lo,hi,i*100);
 const step=new Float32Array(bins).fill(-48);
 for(let i=100;i<230;i++){const r=meter.observe(step,hz,lo,hi,i*100);if(i>=120)check(r.snr===null,"uniform noise step");}
 meter.observe(stationary,hz,lo,hi,30000);check(meter.current.snr===null&&meter.ref===null,"clock gap resets");
 check(meter.observe(new Float32Array(bins).fill(-Infinity),hz,lo,hi,30100).snr===null,"silent input");
 return checks;
}
console.log('SNR checks passed:',meterTests(require('../ssb/interface/snr_meter.js')));
