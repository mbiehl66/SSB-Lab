const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const root=path.join(__dirname,'..');
test('an invalid sample does not silence the output stage',()=>{
 let Processor;
 const context={sampleRate:48000,registerProcessor:(_,p)=>{Processor=p;},AudioWorkletProcessor:class{constructor(){this.port={postMessage(){}};}}};
 vm.runInNewContext(fs.readFileSync(path.join(root,'worklets/output_worklet.js'),'utf8'),context);
 const node=new Processor();let n=0;
 const block=bad=>{
  const x=Float32Array.from({length:128},()=>.1*Math.sin(2*Math.PI*1000*n++/48000));if(bad)x[5]=bad;
  const out=[[new Float32Array(128)],[new Float32Array(128)]];node.process([[x,x]],out);
  return Math.max(...out[0][0].map(Math.abs));
 };
 for(let i=0;i<400;i++)block();
 block(NaN);block(Infinity);
 let peak=0;for(let i=0;i<400;i++)peak=block();
 assert(peak>.01,'output peak '+peak);
});
const ui=fs.readFileSync(path.join(root,'ssb/interface/interface.html'),'utf8');
function monitor(){
 const a=ui.indexOf('let soundLostAt=0'),b=ui.indexOf('async function checkSound',a);
 const an=v=>({v,fftSize:8,getFloatTimeDomainData(x){x.fill(this.v);}});
 const live={sourceMode:'usb',playing:true,ctx:{state:'running',currentTime:0},analyser:an(.1),finalAnalyser:an(.1)};
 const lost=new Function('live','engineSwitching','speakersReopening',ui.slice(a,b)+'\nreturn soundLost;')(live,false,false);
 return {live,run(ms,clock=1){let r=false;for(let t=0;t<ms;t+=500){this.t=(this.t||0)+500;live.ctx.currentTime+=.5*clock;r=lost(this.t)||r;}return r;}};
}
test('lost sound is noticed only while a signal arrives',()=>{
 for(const dead of [0,NaN]){const m=monitor();assert.equal(m.run(5000),false);m.live.finalAnalyser.v=dead;assert.equal(m.run(1500),false);assert.equal(m.run(2000),true);}
 const quiet=monitor();quiet.live.analyser.v=0;quiet.live.finalAnalyser.v=0;assert.equal(quiet.run(10000),false);
 const held=monitor();held.live.ctx.state='suspended';held.live.finalAnalyser.v=0;assert.equal(held.run(10000,false),false);
});
test('a stopped audio clock is noticed',()=>{const m=monitor();m.run(1000);assert.equal(m.run(5000,false),true);});
test('a slow audio clock is noticed, a late check is not',()=>{
 const slow=monitor();slow.run(1000);assert.equal(slow.run(9000,.23),true);
 const fine=monitor();assert.equal(fine.run(20000,.97),false);
 const slept=monitor();slept.run(3000);slept.t+=600000;assert.equal(slept.run(9000),false);
});
