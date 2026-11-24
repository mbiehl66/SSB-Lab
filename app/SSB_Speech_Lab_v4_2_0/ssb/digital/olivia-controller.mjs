// SPDX-License-Identifier: GPL-3.0-or-later
// Browser-only Olivia receiver lifecycle. No Node or external fldigi required.
export class OliviaWorkerReceiver {
 constructor(options,onResult,onError){
  this.pending=0; this.closed=false;
  this.worker=new Worker('/olivia-worker.mjs',{type:'module'});
  this.worker.onmessage=({data})=>{
   if(this.closed)return;
   if(data.type==='result'){this.pending--;onResult(data);}
   else if(data.type==='error'){this.close();onError(data.message);}
  };
  this.worker.onerror=e=>{if(!this.closed){this.close();onError(e.message||'Worker failed');}};
  this.worker.postMessage({type:'start',options});
 }
 feed(samples){
  if(this.closed)return;
  if(this.pending>=24){this.close();throw Error('Olivia audio overrun; restart RX');}
  const copy=new Float32Array(samples);
  this.pending++;this.worker.postMessage({type:'audio',samples:copy},[copy.buffer]);
 }
 close(){if(!this.closed){this.closed=true;this.worker.terminate();}}
}
