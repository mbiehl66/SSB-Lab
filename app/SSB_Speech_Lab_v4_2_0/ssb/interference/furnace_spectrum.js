// Causal 48 -> 12 kHz detector path. The audible signal remains at 48 kHz.
// 97-tap Hamming-windowed sinc, 4.5 kHz cutoff, matching scipy firwin.
class FurnaceSpectrum {
  constructor() {
    const n=1024;
    this.fir=new Float64Array(97);this.history=new Float64Array(97);
    let sum=0;
    for(let i=0;i<97;i++){
      const m=i-48,fc=4500/48000;
      const v=(m===0?2*fc:Math.sin(2*Math.PI*fc*m)/(Math.PI*m))*(.54-.46*Math.cos(2*Math.PI*i/96));
      this.fir[i]=v;sum+=v;
    }
    for(let i=0;i<97;i++)this.fir[i]/=sum;
    this.ring=new Float64Array(n);this.re=new Float64Array(n);this.im=new Float64Array(n);
    this.window=new Float64Array(n);this.reverse=new Uint16Array(n);
    this.cos=new Float64Array(n/2);this.sin=new Float64Array(n/2);
    this.mag=new Float64Array(n/2);this.db=new Float32Array(n/2);
    this.db.fill(-240);
    for(let i=0;i<n;i++){
      this.window[i]=.42-.5*Math.cos(2*Math.PI*i/(n-1))+.08*Math.cos(4*Math.PI*i/(n-1));
      let x=i,r=0;for(let j=0;j<10;j++){r=(r<<1)|(x&1);x>>=1;}this.reverse[i]=r;
    }
    for(let i=0;i<n/2;i++){this.cos[i]=Math.cos(2*Math.PI*i/n);this.sin[i]=-Math.sin(2*Math.PI*i/n);}
    this.hp=0;this.rp=0;this.phase=0;this.hop=0;
    this.kernel=Kernel.create(2);
    if(this.kernel){
      const at=this.kernel.array('furnace',Uint8Array,this.kernel.run.furnace_size()).byteOffset;
      // Order in kernel.c: fir, history, ring, re, im, window, cos, sin, mag, db, reverse, ...
      const values=new Float64Array(this.kernel.memory.buffer,at,97*2+1024*4+512*3),db=at+values.byteLength;
      values.set(this.fir);values.set(this.window,194+3072);values.set(this.cos,194+4096);values.set(this.sin,194+4608);
      new Int32Array(this.kernel.memory.buffer,db+2048,n).set(this.reverse);
      this.at=at;this.kernelDb=new Float32Array(this.kernel.memory.buffer,db,512);this.block=this.kernel.array('block',Float32Array,128);
    }
  }
  // At most one new spectrum per 128 samples: they are 384 samples apart.
  pushBlock(input){
    if(!this.kernel){let ready=false;for(const x of input)ready=this.push(x)||ready;return ready;}
    this.block.set(input);
    if(!this.kernel.run.furnace_push(this.block.byteOffset,128,this.at))return false;
    this.db.set(this.kernelDb);return true;
  }
  push(x){
    this.history[this.hp]=x;this.hp=(this.hp+1)%97;
    if(++this.phase<4)return false;
    this.phase=0;
    let p=this.hp-1,s=0;
    for(let j=0;j<97;j++){if(p<0)p=96;s+=this.fir[j]*this.history[p--];}
    this.ring[this.rp]=s;this.rp=(this.rp+1)&1023;
    if(++this.hop<96)return false;
    this.hop=0;this.transform();return true;
  }
  transform(){
    const n=1024,re=this.re,im=this.im;
    for(let i=0;i<n;i++){const j=this.reverse[i];re[j]=this.ring[(this.rp+i)&1023]*this.window[i];im[j]=0;}
    for(let size=2;size<=n;size*=2){
      const half=size/2,step=n/size;
      for(let start=0;start<n;start+=size)for(let j=0;j<half;j++){
        const a=start+j,b=a+half,k=j*step,c=this.cos[k],s=this.sin[k];
        const tr=c*re[b]-s*im[b],ti=s*re[b]+c*im[b];
        re[b]=re[a]-tr;im[b]=im[a]-ti;re[a]+=tr;im[a]+=ti;
      }
    }
    for(let i=0;i<n/2;i++){
      const m=Math.hypot(re[i],im[i])/n;
      this.mag[i]=.2*this.mag[i]+.8*m;this.db[i]=20*Math.log10(this.mag[i]+1e-12);
    }
  }
}
function configureFurnaceSpectrum(owner,enabled){
  if(enabled&&owner.fs===48000){if(!owner.furnaceSpectrum)owner.furnaceSpectrum=new FurnaceSpectrum();}
  else owner.furnaceSpectrum=null;
}
