/* Playback only: bounded PCM ring, clock correction and device-rate conversion. */
class RadioPlayer extends AudioWorkletProcessor {
  constructor(options) {
    super();
    const contest=options.processorOptions.contest;
    this.target=contest?576:1440; this.limit=contest?1200:3360;
    this.ring=new Float32Array(this.limit); this.head=0; this.n=0;
    this.phase=0; this.ready=false; this.ratio=1; this.gaps=0; this.over=0; this.under=0; this.last=null; this.ticks=0;
    this.port.onmessage=({data})=>{
      if(data.gap || (this.last!==null && data.seq!==this.last+1)){this.gaps++; this.clear();}
      this.last=data.seq;
      let x=data.samples;
      if(this.n+x.length>this.limit){this.over++;this.clear();x=x.subarray(Math.max(0,x.length-this.target));}
      for(let i=0;i<x.length;i++){this.ring[(this.head+this.n)%this.limit]=x[i];this.n++;}
    };
  }
  clear(){this.n=0;this.head=0;this.phase=0;this.ready=false;this.ratio=1;}
  process(_,outputs){
    const y=outputs[0][0]; if(!y)return true; y.fill(0);
    const base=48000/sampleRate;
    if(!this.ready && this.n>=Math.max(this.target,Math.ceil(y.length*base)+2))this.ready=true;
    if(this.ready){
      const wanted=1+Math.max(-.002,Math.min(.002,(this.n-this.target)/48000*.15));
      this.ratio=.995*this.ratio+.005*wanted;
      const step=base*this.ratio;
      if(this.phase+step*y.length+1>=this.n){this.under++;this.clear();}
      else{
        for(let i=0;i<y.length;i++){const p=this.phase+i*step,j=Math.floor(p),f=p-j;
          y[i]=this.ring[(this.head+j)%this.limit]*(1-f)+this.ring[(this.head+j+1)%this.limit]*f;}
        const end=this.phase+step*y.length,k=Math.floor(end);this.head=(this.head+k)%this.limit;this.n-=k;this.phase=end-k;
      }
    }
    if(++this.ticks%Math.max(1,Math.round(sampleRate/y.length/4))===0)this.port.postMessage({buffer_ms:this.n/48,gaps:this.gaps,overruns:this.over,underruns:this.under});
    return true;
  }
}
registerProcessor('radio-player',RadioPlayer);
