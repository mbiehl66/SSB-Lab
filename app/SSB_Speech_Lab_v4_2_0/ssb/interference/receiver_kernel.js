// The receive filters in WebAssembly, for the common front end and the neural
// engine. The owner's JavaScript objects calculate the coefficients; the filter
// memory stays in the kernel.
const FRONT_FIELDS=['enabled','v3','threshold','maxRun','envAlpha','envelope','lastSample','blankRun','impulses',
 'bandpass','sharp','sharpBlend','sharpFade','sharpRested','strength','notchAlpha','alpha','inputPower','outputPower','afterFurnace','afterSolar'];
class ReceiverKernel{
 static create(owner){const kernel=owner.fs===48000?Kernel.create(10):null;return kernel&&new ReceiverKernel(owner,kernel);}
 constructor(owner,kernel){
  this.owner=owner;this.kernel=kernel;this.stale=true;this.notchesStale=true;
  this.field=Object.fromEntries(FRONT_FIELDS.map((n,i)=>[n,i]));
  this.state=kernel.array('state',Float64Array,FRONT_FIELDS.length);
  this.blanker=kernel.array('blanker',Uint8Array,kernel.run.blanker_size()).byteOffset;
  this.filters=kernel.array('filters',Float64Array,12*7);
  this.notches=kernel.array('notches',Float64Array,240*9);this.counts=kernel.array('counts',Int32Array,5);
  this.input=kernel.array('input',Float32Array,128);this.output=kernel.array('output',Float64Array,128);
  this.furnace=kernel.array('furnace',Float32Array,128);this.solar=kernel.array('solar',Float32Array,128);
  for(const n of ['envelope','inputPower','outputPower'])this.state[this.field[n]]=owner[n];
  this.resetBlanker();
 }
 resetBlanker(){this.kernel.run.blanker_init(this.blanker);}
 // The notch bank keeps a tooth's filter memory when it is moved.
 setNotches(items){
  const {bank}=this.owner;
  if(!this.notchesStale)bank.all.forEach((n,i)=>{n.z1=this.notches[9*i+5];n.z2=this.notches[9*i+6];n.mixDepth=this.notches[9*i+8];});
  bank.set(items);this.notchesStale=true;
 }
 load(){
  const o=this.owner,p=o.params,strength=Math.max(0,Math.min(1,Number(p.notch)));
  const values={enabled:p.enable_blanker,v3:p.enable_blanker&&p.blanker_mode==='v3',threshold:Number(p.blank_threshold),
   maxRun:Math.max(1,Math.round(Number(p.blank_max_ms)*o.fs/1000)),envAlpha:1-Math.exp(-1/(o.fs*.085)),
   bandpass:p.enable_bandpass,sharp:p.band_order===8,sharpFade:o.sharpFade,strength:p.enable_notch?strength:0,notchAlpha:o.bank.alpha,alpha:o.alpha};
  for(const n in values)this.state[this.field[n]]=Number(values[n]);
  [...o.hp,...o.lp,...o.hpSharp,...o.lpSharp].forEach((f,i)=>{for(const [k,n] of ['b0','b1','b2','a1','a2'].entries())this.filters[7*i+k]=f[n];});
  this.stale=false;
 }
 loadNotches(){
  this.owner.bank.all.forEach((n,i)=>this.notches.set([n.b0,n.b1,n.b2,n.a1,n.a2,n.z1,n.z2,n.depth,n.mixDepth],9*i));
  Object.values(this.owner.bank.groups).forEach((g,i)=>{this.counts[i]=g.length;});
  this.notchesStale=false;
 }
 run(input,outputs){
  if(this.stale)this.load();
  if(this.notchesStale)this.loadNotches();
  if(input)this.input.set(input);else this.input.fill(0);
  const v=this.state,f=this.field,o=this.owner;
  this.kernel.run.front(this.input.byteOffset,128,v.byteOffset,this.blanker,this.filters.byteOffset,this.notches.byteOffset,this.counts.byteOffset,
   this.output.byteOffset,this.furnace.byteOffset,this.solar.byteOffset);
  outputs[1]?.[0]?.set(this.furnace);outputs[2]?.[0]?.set(this.solar);
  if(v[f.v3])v[f.impulses]=this.kernel.run.blanker_detected(this.blanker);
  o.impulses=v[f.impulses];o.inputPower=v[f.inputPower];o.outputPower=v[f.outputPower];
  return this.output;
 }
}
