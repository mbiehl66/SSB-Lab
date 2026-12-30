// The per-sample loops in WebAssembly (kernel.c). Each processor owns one
// instance. Without WebAssembly, create() returns null and the processors run
// their JavaScript loops, which give the same samples.
const KERNEL_COMPILED=(()=>{
 try{
  // atob() does not exist in an AudioWorklet.
  const digits='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/',value={};
  for(let i=0;i<64;i++)value[digits[i]]=i;
  const text=KERNEL_MODULE.replace(/=+$/,''),bytes=new Uint8Array(Math.floor(text.length*3/4));
  for(let i=0,at=0,bits=0,held=0;i<text.length;i++){
   held=(held<<6|value[text[i]])&0xffffff;bits+=6;
   if(bits>=8){bits-=8;bytes[at++]=held>>bits;}
  }
  return new WebAssembly.Module(bytes);
 }catch{return null;}
})();
class Kernel{
 static create(pages){try{return KERNEL_COMPILED&&new Kernel(pages);}catch{return null;}}
 constructor(pages){
  this.memory=new WebAssembly.Memory({initial:pages,maximum:pages});
  this.run=new WebAssembly.Instance(KERNEL_COMPILED,{env:{memory:this.memory},m:{exp:Math.exp,pow:Math.pow,log10:Math.log10,sin:Math.sin,cos:Math.cos}}).exports;
  this.top=this.run.__heap_base.value;this.arrays=new Map();
 }
 // A zeroed array in the kernel's memory. A repeated name reuses its place.
 array(name,Type,length){
  const size=length*Type.BYTES_PER_ELEMENT;let place=this.arrays.get(name);
  if(!place||place.size<size){
   place={at:(this.top+15)&~15,size};this.top=place.at+size;
   if(this.top>this.memory.buffer.byteLength)throw RangeError('Kernel memory');
   this.arrays.set(name,place);
  }
  return new Type(this.memory.buffer,place.at,length).fill(0);
 }
}
// Copies named properties of an object to and from consecutive kernel doubles.
// The first `changing` ones are changed by the kernel.
class KernelFields{
 constructor(view,at,names,changing,booleans=[]){this.view=view;this.at=at;this.names=names;this.changing=changing;this.flags=names.map(n=>booleans.includes(n));}
 push(from){for(let i=0;i<this.names.length;i++)this.view[this.at+i]=from[this.names[i]];}
 pull(to){for(let i=0;i<this.changing;i++){const v=this.view[this.at+i];to[this.names[i]]=this.flags[i]?v!==0:v;}}
}
function kernelBiquads(view,filters,states=false){
 for(let i=0;i<filters.length;i++){const f=filters[i],k=7*i;view[k]=f.b0;view[k+1]=f.b1;view[k+2]=f.b2;view[k+3]=f.a1;view[k+4]=f.a2;if(states){view[k+5]=f.z1;view[k+6]=f.z2;}}
}
