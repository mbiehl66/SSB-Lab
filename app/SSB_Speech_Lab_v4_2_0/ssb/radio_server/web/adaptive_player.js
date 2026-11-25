/* Opt-in bounded playback, equivalent policy to jitter.py. */
class AdaptiveRadioPlayer extends AudioWorkletProcessor {
  constructor(options) {
    super();
    const contest=options.processorOptions.contest;
    this.fastCatchup=!!options.processorOptions.fastCatchup;
    this.minimum=contest?576:1440;this.maximum=contest?2880:5760;this.limit=contest?3840:7680;
    this.target=this.minimum;this.ring=new Float32Array(this.limit);this.head=0;this.n=0;
    this.last=null;this.lastSize=0;this.ready=false;this.phase=0;this.ratio=1;this.stable=0;this.ticks=0;
    this.gaps=0;this.under=0;this.over=0;this.concealed=0;this.discarded=0;this.silent=0;this.duplicates=0;this.unfilled=0;
    this.port.onmessage=({data})=>this.push(data.seq,data.samples,data.gap);
  }
  clear(){this.discarded+=this.n;this.n=0;this.head=0;this.ready=false;this.phase=0;this.ratio=1;this.stable=0;}
  append(value){if(this.n===this.limit){this.head=(this.head+1)%this.limit;this.n--;this.discarded++;}this.ring[(this.head+this.n)%this.limit]=value;this.n++;}
  push(seq,x,gap){
    if(this.last!==null&&seq<=this.last&&!gap){this.duplicates++;return;}
    const missing=this.last===null?0:Math.max(0,seq-this.last-1),n=missing*this.lastSize;
    let fill=0;
    if(gap||missing){this.gaps++;this.stable=0;
      if(!gap&&missing<=2&&this.lastSize===x.length&&this.n&&n<=960){fill=n;this.concealed+=n;}
      else{this.unfilled+=n;this.clear();}
    }
    this.last=seq;this.lastSize=x.length;
    if(this.n+fill+x.length>this.limit){this.over++;this.stable=0;this.phase=0;}
    for(let i=0;i<fill;i++)this.append(0);
    for(const v of x)this.append(v);
  }
  state(){return {buffer_ms:this.n/48,target_ms:this.target/48,limit_ms:this.limit/48,underruns:this.under,overruns:this.over,gaps:this.gaps,ratio:this.ratio,concealed_samples:this.concealed,discarded_samples:this.discarded,silent_frames:this.silent,duplicates:this.duplicates,unfilled_gap_samples:this.unfilled,fast_catchup:this.fastCatchup};}
  process(_,outputs){
    const y=outputs[0][0];if(!y)return true;y.fill(0);
    const base=48000/sampleRate;
    if(!this.ready&&this.n>=Math.max(this.target,Math.ceil(y.length*base)+2))this.ready=true;
    if(!this.ready)this.silent+=y.length;
    else{
      const excess=this.n-this.target,fast=this.fastCatchup&&excess>240;
      const wanted=1+Math.max(-.002,Math.min(fast?.01:.002,excess/48000*(fast?.5:.15)));this.ratio=.995*this.ratio+.005*wanted;
      const step=base*this.ratio;let i=0;
      for(;i<y.length;i++){const p=this.phase+i*step;if(p>=this.n)break;const j=Math.floor(p),f=p-j;y[i]=this.ring[(this.head+j)%this.limit]*(1-f)+this.ring[(this.head+Math.min(j+1,this.n-1))%this.limit]*f;}
      if(i<y.length){this.under++;this.silent+=y.length-i;this.n=0;this.head=0;this.phase=0;this.ready=false;this.ratio=1;this.stable=0;this.target=Math.min(this.maximum,this.target+384);}
      else{const end=this.phase+step*y.length,k=Math.floor(end),used=Math.min(k,this.n);this.head=(this.head+used)%this.limit;this.n-=used;this.phase=end-k;this.stable+=y.length*base;if(this.stable>=5*48000){this.target=Math.max(this.minimum,this.target-48);this.stable-=48000;}}
    }
    if(++this.ticks%Math.max(1,Math.round(sampleRate/y.length/4))===0)this.port.postMessage(this.state());
    return true;
  }
}
registerProcessor('radio-adaptive-player',AdaptiveRadioPlayer);
