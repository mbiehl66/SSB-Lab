/* Regression: real-time PCM must never replay a second of stale audio. */
const test=require('node:test'),assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,
 '../app/SSB_Speech_Lab_v4_2_0/ssb/audio/pcm_source.js'),'utf8');
const messages=[];
let Processor;
const ctx={Float32Array,AudioWorkletProcessor:class {
 constructor(){this.port={onmessage:null,postMessage:d=>messages.push(d)};}
},registerProcessor(name,type){assert.equal(name,'pcm-source');Processor=type;}};
vm.runInNewContext(source,ctx);
function send(p,values){const data=new Float32Array(1024);if(typeof values==='number')data.fill(values);else data.set(values);p.port.onmessage({data:{type:'pcm',buffer:data.buffer}});}
function render(p,count=8){const out=new Float32Array(count*128);for(let i=0;i<count;i++)p.process([],[[out.subarray(i*128,(i+1)*128)]]);return out;}
test('steady PCM is bit-for-bit preserved across adjacent blocks',()=>{
 const p=new Processor();
 const a=Float32Array.from({length:1024},(_,i)=>Math.sin(i*.2)*.4);
 const b=Float32Array.from({length:1024},(_,i)=>Math.cos(i*.2)*.4);
 send(p,a);send(p,b);
 assert.deepEqual(Array.from(render(p)),Array.from(a));
 assert.deepEqual(Array.from(render(p)),Array.from(b));
 assert.equal(p.droppedBlocks,0);assert.equal(p.underruns,0);
});
test('80-block burst is reduced to latest six blocks, not a 1.7 second delay',()=>{
 const p=new Processor();
 for(let i=1;i<=80;i++)send(p,i/100);
 assert.equal(p.queue.length,6);
 assert.equal(p.droppedBlocks,74);
 const out=render(p);
 assert.ok(out[500]>.74,'the reader is replaying old speech');
 assert.ok(Number.isFinite(out[500]));
 assert.ok(p.queue.length<=6);
});
test('late burst cannot extend queue indefinitely; reports loss and recent delay',()=>{
 const p=new Processor();for(let i=0;i<20;i++)send(p,i/20);
 render(p,3);
 for(let i=20;i<180;i++)send(p,i/180);
 const out=render(p,16);
 assert.ok(p.queue.length<=6);
 assert.ok(p.droppedBlocks>150);
 assert.ok(Math.max(...out)<1.01);
 assert.ok(messages.some(m=>m.type==='state'&&m.droppedBlocks>0&&m.queued<=7));
});
test('an underrun is reported and playback resumes after a fresh two-block buffer',()=>{
 const p=new Processor();send(p,.1);send(p,.2);
 render(p);render(p);render(p);
 assert.equal(p.underruns,1);
 send(p,.3);
 assert.equal(Math.max(...render(p)),0,'one stale packet must not restart output');
 send(p,.4);
 const out=render(p);assert.ok(out[800]>.29);
});
