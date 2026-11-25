// Non-audible raw-AF analysis tap. No FFT, network, model or buffering of the
// audible signal on the real-time thread. Post contiguous 100 ms mono packets.
class RawSnrVadTap extends AudioWorkletProcessor{
 constructor(){super();this.packet=new Float32Array(4800);this.fill=0;}
 process(inputs,outputs){
  const x=inputs[0]?.[0],out=outputs[0]?.[0];
  if(out)out.fill(0);
  if(!x){this.fill=0;return true;}
  for(let i=0;i<x.length;i++){
   this.packet[this.fill++]=x[i];
   if(this.fill===4800){
    this.port.postMessage({audio:this.packet.buffer,end:currentFrame+i+1},[this.packet.buffer]);
    this.packet=new Float32Array(4800);this.fill=0;
   }
  }
  return true;
 }
}
registerProcessor('ssb-raw-snr-vad',RawSnrVadTap);
