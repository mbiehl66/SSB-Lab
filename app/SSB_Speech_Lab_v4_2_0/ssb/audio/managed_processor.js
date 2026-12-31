// Lifecycle and silence handling shared by every live AudioWorklet.
//
// 1. A processor whose process() returns true runs until its AudioContext
//    closes, even after disconnect(). {type:'stop'} ends it.
// 2. Recursive filters fed with digital silence decay into subnormal numbers,
//    which Intel CPUs process many times more slowly. Silent input samples are
//    replaced with noise at -180 dBFS. Audible samples are not changed.
// 3. With idle:true, a processor without any input for 1 s stops calculating
//    until audio is connected again (the enhancement branch not in use).
const QUIET_LIMIT=1e-9;
const QUIET_NOISE=(()=>{
 const noise=new Float32Array(8192);let seed=1;
 for(let i=0;i<noise.length;i++){seed=(Math.imul(seed,1103515245)+12345)>>>0;noise[i]=(seed/2147483648-1)*QUIET_LIMIT;}
 return noise;
})();
const LIFT=(()=>{const k=Kernel.create(2);if(!k)return null;k.array('noise',Float32Array,8192).set(QUIET_NOISE);return {lift:k.run.lift,noise:k.arrays.get('noise').at,block:k.array('block',Float32Array,128)};})();
function liftSilence(source,target,position){
 if(LIFT&&target.length===128){
  if(source)LIFT.block.set(source);else LIFT.block.fill(0);
  LIFT.lift(LIFT.block.byteOffset,128,LIFT.noise,position&8191);target.set(LIFT.block);return target;
 }
 for(let i=0;i<target.length;i++){
  const x=source?source[i]:0;
  target[i]=x<QUIET_LIMIT&&x>-QUIET_LIMIT?QUIET_NOISE[(position+i)&8191]:x;
 }
 return target;
}
function registerManagedProcessor(name,Core,{idle=false}={}){
 registerProcessor(name,class extends Core{
  constructor(options){
   super(options);
   this.stopped=false;this.quietPosition=0;this.unfed=0;this.lifted=[[]];
   const handle=this.port.onmessage;
   this.port.onmessage=e=>{
    if(e.data?.type==='stop'){this.stopped=true;return;}
    return handle?.call(this.port,e);
   };
  }
  process(inputs,outputs,parameters){
   if(this.stopped)return false;
   const source=inputs[0]||[],length=outputs[0]?.[0]?.length||128;
   if(source.length)this.unfed=0;
   else if(idle&&(this.unfed+=length)>sampleRate)return true; // outputs arrive zeroed
   const lifted=this.lifted[0],channels=Math.max(1,source.length);
   if(lifted.length!==channels||lifted[0].length!==length)this.lifted[0]=Array.from({length:channels},()=>new Float32Array(length));
   for(let c=0;c<channels;c++)liftSilence(source[c],this.lifted[0][c],this.quietPosition);
   this.quietPosition=(this.quietPosition+length)&8191;
   return super.process(this.lifted,outputs,parameters);
  }
 });
}
