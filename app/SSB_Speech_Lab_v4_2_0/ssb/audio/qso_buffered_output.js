// Fixed sample-indexed buffer: 1000 ms lookahead + 300 ms evidence deadline.
class QsoBufferedOutput {
 constructor(fs,session,send){
  if(fs!==48000)throw Error('QSO output requires 48 kHz');
  this.fs=fs;this.session=session;this.send=send;this.frameSize=960;
  this.transportFrames=15;this.delaySamples=65*960;this.audio=new Float32Array(this.delaySamples);
  this.packet=new Float32Array(9600);this.regulator=new QsoOutputRegulator();this.pending=new Map();
  this.count=0;this.nextSeq=0;this.packetFill=0;this.packetSeq=0;this.currentGain=1;this.gainStep=0;
  this.last=null;this.missing=0;this.rejected=0;this.failed=false;
 }
 evidence(session,frames){
  if(session!==this.session||this.failed||!Array.isArray(frames))return;
  const captured=Math.floor(this.count/960);
  for(const f of frames){
   if(!f||!Number.isSafeInteger(f.sequence)||f.sequence<this.nextSeq||f.sequence>=captured||this.pending.has(f.sequence)||this.pending.size>=80){this.rejected++;continue;}
   this.pending.set(f.sequence,f);
  }
 }
 fail(session){if(session===this.session){this.failed=true;this.pending.clear();}}
 tick(x,ref,useGain=true){
  const n=this.count,off=n%960,frame=Math.floor(n/960);
  if(off===0&&frame>=this.transportFrames){
   const seq=frame-this.transportFrames;this.nextSeq=seq+1;
   const f=this.pending.get(seq);this.pending.delete(seq);if(!f)this.missing++;
   this.last=this.regulator.push(f||{sequence:seq,valid:false});
   const target=this.last&&this.last.evidenceValid&&!this.failed&&useGain?this.last.gain:1;
   this.gainStep=(target-this.currentGain)/960;
  }
  const idx=n%this.delaySamples,y=n>=this.delaySamples?this.audio[idx]:0;
  this.audio[idx]=Number.isFinite(x)?x:0;
  if(!this.failed){
   this.packet[this.packetFill]=Number.isFinite(ref)?ref:0;this.packet[4800+this.packetFill]=Number.isFinite(x)?x:0;
   if(++this.packetFill===4800){
    const audio=this.packet.buffer;this.send({type:'qso_audio',session:this.session,sequence:this.packetSeq++,audio},[audio]);this.packet=new Float32Array(9600);this.packetFill=0;
   }
  }
  this.count++;
  if(!useGain||this.failed){this.currentGain=1;this.gainStep=0;}else this.currentGain+=this.gainStep;
  return y*this.currentGain;
 }
 diagnostics(){return {qso_active:true,qso_delay_ms:1300,qso_failed:this.failed,qso_missing_frames:this.missing,qso_rejected_frames:this.rejected,qso_gain_db:20*Math.log10(Math.max(this.currentGain,1e-8)),qso_pause_db:this.last&&this.last.evidenceValid&&!this.failed?-20*Math.log10(Math.max(this.last.pauseGain,1e-8)):0};}
}
