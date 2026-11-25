'use strict';
function tests(Meter,RawSnrSpectrum,eligible){
 let n=0;const ck=(v,m)=>{if(!v)throw Error(m);n++};
 const a=new Float32Array(1024).fill(-60),b=a.slice(),hz=3,lo=250,hi=2950,k0=Math.ceil(lo/hz),k1=Math.floor(hi/hz),bins=k1-k0+1,half=Math.floor(bins/2);
 for(let k=k0;k<k0+half;k++)b[k]+=10*Math.log10(1+bins/half);
 let m=new Meter();
 for(let i=0;i<15;i++)m.observe(a,hz,lo,hi,i*100,.1);
 ck(m.ref?.kind==='vad','short aligned reference');
 for(let i=15;i<35;i++)m.observe(b,hz,lo,hi,i*100,.99);
 ck(m.current.referenceKind==='vad'&&Math.abs(m.current.snr)<.01,'known mixed power');
 ck(eligible(m.current,{snr:null},100),'fallback');
 ck(!eligible(m.current,{snr:0},100),'stable priority');
 ck(!eligible(m.current,{snr:null},351),'stale rejected');
 for(const p of [null,.51,NaN]){
  m=new Meter();for(let i=0;i<15;i++)m.observe(a,hz,lo,hi,i*100,p);
  ck(m.ref===null,'missing or high VAD cannot acquire');
 }
 m=new Meter();for(let i=0;i<15;i++)m.observe(a,hz,lo,hi,i*100,i===6?null:.1);
 ck(!m.ref,'incomplete context');
 m.observe(a,hz,lo,hi,2000,.1);ck(!m.ref,'gap reset');
 const fft=new RawSnrSpectrum();let spectrum;
 for(let j=0;j<4;j++){const packet=Float32Array.from({length:4800},(_,i)=>.2*Math.sin(2*Math.PI*1500*(j*4800+i)/48000));spectrum=fft.push(packet);}
 const k=spectrum.indexOf(Math.max(...spectrum));ck(k===512,'FFT bin');ck(Math.abs(spectrum[k]-20*Math.log10(.2*.42/2))<.01,'FFT amplitude');
 return n;
}
const Meter=require('../ssb/interface/snr_meter.js');const {RawSnrSpectrum,rawReferenceEligible}=require('../ssb/interface/raw_snr_spectrum.js');console.log('Raw VAD SNR checks:',tests(Meter,RawSnrSpectrum,rawReferenceEligible));
