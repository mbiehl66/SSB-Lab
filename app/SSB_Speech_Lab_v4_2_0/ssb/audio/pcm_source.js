// Plays PCM blocks pushed by the page from the server-side capture stream.
// Retain a small jitter buffer, not a second of obsolete live speech.
class PcmSource extends AudioWorkletProcessor {
  constructor(){
    super();
    this.queue=[];
    this.current=null;
    this.offset=0;
    this.underruns=0;
    this.droppedBlocks=0;
    this.received=0;
    this.started=false;
    this.target=2;          // ~43ms nominal browser buffer
    this.maxQueue=6;        // <128ms queued PCM
    this.discontinuity=false;
    this.lastOut=0;
    this.fadeRemaining=0;
    this.port.onmessage=e=>{
      const d=e.data;
      if(!d||d.type!=='pcm')return;
      this.queue.push(new Float32Array(d.buffer));
      this.received++;
      // A stalled reader must drop stale blocks, preserving recent samples.
      while(this.queue.length>this.maxQueue){
        this.queue.shift();
        this.droppedBlocks++;
        this.discontinuity=true;
      }
      if(this.received%8===0)this.reportState();
    };
  }
  reportState(){
    this.port.postMessage({type:'state',
      queued:this.queue.length+(this.current?Math.max(0,this.current.length-this.offset)/1024:0),
      underruns:this.underruns,droppedBlocks:this.droppedBlocks,
      started:this.started,target:this.target});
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
        if(this.current&&this.discontinuity){
          this.discontinuity=false;
          this.fadeRemaining=48; // 1ms crossfade after stale samples
          this.fadeStart=this.lastOut;
        }
        if(!this.current){
          // Starved: silence, and wait for the buffer to fill again.
          this.underruns++;
          this.started=false;
          this.lastOut=0;
          this.reportState();
          for(let j=i;j<out.length;j++)out[j]=0;
          return true;
        }
      }
      let y=this.current[this.offset++];
      if(this.fadeRemaining>0){
        const w=(49-this.fadeRemaining)/48;
        y=this.fadeStart*(1-w)+y*w;
        this.fadeRemaining--;
      }
      out[i]=this.lastOut=y;
    }
    return true;
  }
}
registerProcessor('pcm-source',PcmSource);
