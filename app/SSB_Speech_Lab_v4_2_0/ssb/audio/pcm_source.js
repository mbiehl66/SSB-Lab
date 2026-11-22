// Plays PCM blocks pushed by the page from the server-side capture stream.
// Four blocks (~85 ms) are buffered before playback starts: the stream arrives
// in 21 ms chunks over HTTP, and running with a single block queued produced
// underruns on the first seconds of every start.
class PcmSource extends AudioWorkletProcessor {
  constructor(){
    super();
    this.queue=[];
    this.current=null;
    this.offset=0;
    this.underruns=0;
    this.received=0;
    this.started=false;
    this.target=4;
    this.port.onmessage=e=>{
      const d=e.data;
      if(!d||d.type!=='pcm')return;
      this.queue.push(new Float32Array(d.buffer));
      this.received++;
      // A stalled reader must not grow the queue without bound.
      while(this.queue.length>48)this.queue.shift();
      if(this.received%50===0)this.port.postMessage({type:'state',queued:this.queue.length,underruns:this.underruns,started:this.started});
    };
  }
  process(inputs,outputs){
    const out=outputs[0]&&outputs[0][0];
    if(!out)return true;
    if(!this.started){
      if(this.queue.length<this.target){out.fill(0);return true;}
      this.started=true;
    }
    for(let i=0;i<out.length;i++){
      if(!this.current||this.offset>=this.current.length){
        this.current=this.queue.shift()||null;
        this.offset=0;
        if(!this.current){
          // Starved: silence, and wait for the buffer to fill again.
          this.underruns++;
          this.started=false;
          for(let j=i;j<out.length;j++)out[j]=0;
          return true;
        }
      }
      out[i]=this.current[this.offset++];
    }
    return true;
  }
}
registerProcessor('pcm-source',PcmSource);
