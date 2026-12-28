'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const app=path.join(__dirname,'../app/SSB_Speech_Lab_v4_2_0');
const worker=fs.readFileSync(path.join(app,'ssb/suppression/neural/neural_transport_worker.js'),'utf8');
const ui=fs.readFileSync(path.join(app,'ssb/interface/interface.html'),'utf8');
const transportUi=fs.readFileSync(path.join(app,'ssb/suppression/neural/neural_transport_ui.js'),'utf8');

// A virtual clock and a server that answers after serviceMs(count, t), or not
// at all while frozen(t). It keeps the exactly-once contract of transport.py.
async function run({seconds,serviceMs,frozen=()=>false,maxLost}){
 let time=0,nextId=1;const timers=new Map();
 const setT=(f,ms=0)=>{timers.set(nextId,{at:time+Math.max(0,ms),f});return nextId++;},clearT=id=>timers.delete(id);
 const flush=()=>new Promise(r=>setImmediate(r));
 let expected=0,cached=null,processed=0;
 class Socket{
  static OPEN=1;
  constructor(){this.readyState=0;const open=()=>{if(this.readyState===3)return;if(frozen(time)){setT(open,10);return;}this.readyState=1;this.onopen?.();};setT(open,1);}
  close(){this.readyState=3;}
  send(msg){
   const bytes=msg.slice(),v=new DataView(bytes.buffer),seq=v.getUint32(0,true),count=v.getUint32(4,true),t=time;
   const reply=()=>{
    if(frozen(time)){setT(reply,10);return;}
    if(!(cached&&cached.seq===seq)){assert.equal(seq,expected,'server receives packets in order');expected+=count;processed+=count;cached={seq,count};}
    if(this.readyState!==1)return;
    const head=new TextEncoder().encode(JSON.stringify({seq,count,inference_ms:5})),out=new Uint8Array(4+head.length+bytes.length-8);
    new DataView(out.buffer).setUint32(0,head.length,true);out.set(head,4);out.set(bytes.slice(8),4+head.length);this.onmessage?.({data:out.buffer});
   };
   setT(reply,serviceMs(count,t));
  }
 }
 const results=[],failures=[],self={location:{href:'http://127.0.0.1/'},postMessage:m=>{if(m.type==='failure')failures.push({...m,at:time});}};
 new Function('self','WebSocket','performance','setTimeout','clearTimeout',worker)(self,Socket,{timeOrigin:0,now:()=>time},setT,clearT);
 const port={postMessage:m=>results.push({start:m.start,at:time}),close(){}};
 self.onmessage({data:{type:'init',session:{id:'x',packetMs:40,packetSamples:8,bufferMs:240,maxLost},port}});
 for(let i=0;i<seconds*25;i++)setT(()=>port.onmessage({data:{type:'chunk',start:i,audio:new Float32Array(8).fill(i).buffer}}),100+i*40);
 while(timers.size){
  const [id,next]=[...timers].reduce((a,b)=>b[1].at<a[1].at?b:a);
  if(next.at>seconds*1000+100)break;
  timers.delete(id);time=next.at;next.f();await flush();
 }
 return {results,failures,processed};
}

test('a frozen server does not end DPDF, and playback resumes in order',async()=>{
 for(const pause of [400,900,3000]){
  const r=await run({seconds:12,serviceMs:c=>8*c,frozen:t=>t>4000&&t<4000+pause,maxLost:.35});
  assert.deepEqual(r.failures,[],pause+' ms pause');
  const starts=r.results.map(x=>x.start);
  assert.ok(starts.every((v,i)=>!i||v>starts[i-1]),'ordered without repeats');
  const after=r.results.filter(x=>100+x.start*40>4000+pause+200);
  assert.ok(after.length>=(12000-4000-pause-200)/40-5&&after.every(x=>x.at-(100+x.start*40)<200),'on time again after '+pause+' ms');
 }
});
test('slow batches are not mistaken for a lost connection',async()=>{
 const r=await run({seconds:10,serviceMs:(c,t)=>t>3000&&t<3100?230:36*c,maxLost:.35});
 assert.deepEqual(r.failures,[]);
});
test('a computer that is always too slow is reported as such, for either limit',async()=>{
 for(const maxLost of [.12,.35]){
  const r=await run({seconds:20,serviceMs:c=>80*c,maxLost});
  assert.equal(r.failures.length,1);assert.equal(r.failures[0].tooSlow,true);assert.ok(r.failures[0].at<12000);
 }
});
test('an unreachable server still ends DPDF',async()=>{
 const r=await run({seconds:20,serviceMs:c=>8*c,frozen:t=>t>2000,maxLost:.35});
 assert.equal(r.failures.length,1);assert.equal(r.failures[0].tooSlow,false);
});
test('both models are always offered, DPDF-8 is the default and falls back to DPDF-2',async()=>{
 const row=ui.slice(ui.indexOf('<div class="engine-buttons"'),ui.indexOf('</select>',ui.indexOf('id="dpdf-model"')));
 assert.match(row,/data-model="dpdfnet8"[^>]*>DPDF-8</);assert.match(row,/data-model="dpdfnet2"[^>]*>DPDF-2</);
 assert.match(row,/<option value="dpdfnet8" selected>/);
 const source=transportUi.slice(transportUi.indexOf('function fallBackToDpdf2('),transportUi.indexOf('function connectDpdfWorker('));
 const select={value:'dpdfnet8'},ss={dpdfModel:'dpdfnet8',packetMs:40},live={neuralStream:ss,playing:true,neuralFailure:''};let switched=0;
 const f=new Function('live','$','dpdfModelMissing','saveDpdfFailureTrace','localStorage','syncEngineButtons','neuralEngineChanged','selectedDpdfModel','neuralQuickStatus',source+'return fallBackToDpdf2;')(
  live,id=>id==='dpdf-model'?select:{value:'dpdfnet'},()=>false,()=>{},{setItem(){}},()=>{},async()=>{switched++;live.neuralFailure='';},()=>select.value,()=>{});
 assert.equal(f(ss,'slow'),true);await new Promise(r=>setImmediate(r));
 assert.equal(select.value,'dpdfnet2');assert.equal(switched,1);assert.match(live.neuralFailure,/Switched to DPDF-2/);
 const two={dpdfModel:'dpdfnet2'};live.neuralStream=two;assert.equal(f(two,'slow'),false,'DPDF-2 falls back to Conventional');
});
