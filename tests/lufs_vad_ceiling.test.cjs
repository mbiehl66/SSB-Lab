/* Measure the *actual* LUFS controller and full output worklet.
 * Speech-only VAD authority: noisy AF should never be boosted to -14 LUFS. */
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const file=fs.readFileSync(path.join(__dirname,
 '../app/SSB_Speech_Lab_v4_2_0/ssb/audio/rms.js'),'utf8');
const posted=[];
const ctx={
 sampleRate:48000,Float32Array,Float64Array,
 AudioWorkletProcessor:class {
  constructor(){this.port={onmessage:null,postMessage:m=>posted.push(m)};}
 }
};
const {LufsTarget,OutputRmsProcessorCore}=vm.runInNewContext(
 file+'\n;({LufsTarget,OutputRmsProcessorCore})',ctx);
function simulate(lufs,seconds,amplitude,vad,frequency=700){
 const len=Math.round(seconds*48000);
 let maxGain=0,minGain=Infinity;
 for(let i=0;i<len;i++){
  const v=amplitude*Math.sin(2*Math.PI*i*frequency/48000);
  const g=lufs.gainNow(vad);
  lufs.measure(v*g,vad);
  maxGain=Math.max(maxGain,g);minGain=Math.min(minGain,g);
 }
 return {maxGain,minGain,finalGain:lufs.gain,fast:lufs.fastLufs,gated:lufs.lufs};
}
test('no VAD: strong stationary noise cannot trigger positive LUFS makeup',()=>{
 const l=new LufsTarget(48000);
 simulate(l,4,.06,false);
 assert.ok(l.gain<=1.00001,'noise-only audio is being normalized upward');
 assert.equal(l.speechBlocks,0);
 assert.equal(l.vadConfirmed,false);
});
test('VAD speech enables conservative gain after confirmed segments, below +9 dB',()=>{
 const l=new LufsTarget(48000);
 const a=simulate(l,5,.035,true);
 assert.ok(a.finalGain>1.1,'VAD speech failed to trigger controlled normalization');
 assert.ok(a.finalGain<=Math.pow(10,9/20)+.0001,'maximum gain exceeded +9dB');
 assert.ok(l.lufs<-13.9,'speech LUFS overshot the requested -14 ceiling');
});
test('a loud speech burst triggers rapid gain reduction, no slow 400ms overshoot chase',()=>{
 const l=new LufsTarget(48000);
 simulate(l,3,.03,true);
 const before=l.gain;
 simulate(l,.35,.8,true);
 assert.ok(l.gain<before*.6, 'loud burst did not pull LUFS gain down');
 assert.ok(l.fastLufs>-30);
});
test('noise during pause never increases the previous speech gain, and relaxes it',()=>{
 const l=new LufsTarget(48000);
 simulate(l,4,.03,true);
 const start=l.gain;
 const p=simulate(l,3,.035,false);
 assert.ok(p.maxGain<=start+.0001);
 assert.ok(p.finalGain<=Math.max(1,start)-.03);
 assert.equal(l.speechBlocks,0);
});
test('resetting a LUFS profile clears old noise/speech history and makeup',()=>{
 const l=new LufsTarget(48000);
 simulate(l,4,.03,true);
 assert.ok(l.gain>1);
 l.reset();
 assert.equal(l.gain,1);
 assert.equal(l.target,1);
 assert.equal(l.speechBlocks,0);
 assert.equal(l.validAt,-1e12);
});
function makeProcessor(){
 const p=new OutputRmsProcessorCore();
 p.port.onmessage({data:{type:'settings',vadEnabled:true,lufsTarget:true,
   match:false,bypass:true,mode:'speech',gain:1,finalBandLimit:false}});
 p.port.onmessage({data:{type:'fade',target:1,ms:20}});
 return p;
}
function processAudio(p,seconds,amplitude,vad){
 const blocks=Math.ceil(seconds*48000/128);
 let sum=0,n=0;
 for(let b=0;b<blocks;b++){
  if(b%38===0&&vad!==null)
   p.port.onmessage({data:{type:'vad_decision',fraction:vad?1:0}});
  const input=new Float32Array(128),out=new Float32Array(128);
  for(let j=0;j<128;j++)
   input[j]=amplitude*Math.sin(2*Math.PI*700*(b*128+j)/48000);
  p.process([[input,input]],[[out]]);
  if(b>150)for(const y of out){sum+=y*y;n++;}
 }
 return Math.sqrt(sum/Math.max(1,n));
}
test('actual AudioWorklet: high-energy noise with negative VAD does NOT raise LUFS gain',()=>{
 const p=makeProcessor();
 processAudio(p,2,.045,false);
 assert.ok(p.lufs.gain<=1.001);
 assert.equal(p.lufs.vadConfirmed,false);
});
test('actual AudioWorklet: stale/no VAD prevents upward makeup, speech enables it',()=>{
 const p=makeProcessor();
 processAudio(p,1,.025,null);
 assert.ok(p.lufs.gain<=1.001);
 processAudio(p,4,.025,true);
 assert.ok(p.lufs.gain>1.05);
 p.port.onmessage({data:{type:'settings',lufsTarget:false}});
 p.port.onmessage({data:{type:'settings',lufsTarget:true}});
 assert.equal(p.lufs.gain,1);
});
